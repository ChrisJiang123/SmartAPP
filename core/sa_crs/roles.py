"""从已规范化的中文需求定位 EPSG 声明，不推断角色或验证投影可用性。"""

import re
from typing import Literal, NamedTuple

Role = Literal["source", "epsg", "shared"]


class Declaration(NamedTuple):
    role: Role | None
    code: int
    start: int
    end: int


# 只接受紧邻 EPSG 的角色。两个编号的先后顺序不代表转换方向。
VECTOR_EPSG = re.compile(
    r"(?:(?:(?P<source>(?:源|输入)(?:数据)?(?:坐标系|投影)?)"
    r"|(?P<target>(?:计算|目标)(?:坐标系|投影)?)|(?P<shared>按|同用))"
    r"(?:为|是|用|使用|采用|设为)?:?)?"
    r"epsg:?(?P<code>[1-9][0-9]{3,5})"
    r"(?!\d|\.\d|公里|千米|米|(?!(?:csv|geojson|geopackage))[a-z])"
)


# 备选编号常省略第二个 EPSG，标点也可能隔开“或”和前一个编号。
# 只匹配裸编号，两个有 EPSG 标签的声明仍由各工艺核对角色。
_EPSG_LINK = (
    r"[,;、。]?[（(]?(?:或(?:者)?|还是|也?可能|另(?:一(?:个)?)?候选|备选|另选|和|与|以及|及|/)"
    r"(?:编号)?(?:是|为|用)?:?"
)
_EPSG_ALTERNATIVE = re.compile(
    rf"epsg:?[0-9]{{4,6}}{_EPSG_LINK}[0-9]{{4,6}}(?!\d|(?:\.\d+)?(?:米|公里|千米|k?m))"
    rf"|(?<!epsg)(?<!epsg:)(?<![\d.])[0-9]{{4,6}}{_EPSG_LINK}epsg:?[0-9]{{4,6}}"
)


def has_alternative(text: str) -> bool:
    """兼容测绘和地块分区对省略第二个 EPSG 标签的检查。"""
    return _EPSG_ALTERNATIVE.search(text) is not None


def declarations(text: str) -> list[Declaration]:
    items = []
    for match in VECTOR_EPSG.finditer(text):
        role: Role | None = (
            "source"
            if match["source"]
            else "epsg"
            if match["target"]
            else "shared"
            if match["shared"]
            else None
        )
        items.append(Declaration(role, int(match["code"]), match.start(), match.end()))
    return items


# 在声明边界检查多余数字。与编号相邻的 4548 米、4548.5 米等仍留给半径解析。
_BARE = r"[0-9]{4,6}(?![\d.]|千米|公里|米|km|m)"
_CONVERSION = r"(?:(?:转(?:换)?|变换|投影)(?:到|至|为|成)?|→|⇒|->|=>)"
_EXTRA_AFTER = re.compile(
    r"[,;、。]?\(?(?:或(?:者)?|还是)?"
    rf"(?:改[用为]|换[用为成]|另用|另选|备选|另一个(?:选项|候选)?|{_CONVERSION}|建议|编号)"
    rf"(?:编号)?(?:为|是|用)?:?{_BARE}"
    rf"|[,;、。(]{_BARE}"
    r"|[,;、。]\d+(?=[,;、。)]|$)"
    r"|[:_+*/~\-]+(?=\d|[,;、。)]|$)"
)
# CGCS2000 等名称的数字后缀不单独构成一个编号。
_EXTRA_BEFORE = re.compile(rf"(?<![a-z\d._])[0-9]{{4,6}}(?:[:+*/、,;。]|{_CONVERSION})$")
_EITHER = re.compile(r"[,;、。]?\(?(?:或(?:者)?|还是|也?可能|备选|另选)(?:为|是|用)?:?")
_BARE_ROLE = re.compile(
    r"(?:源(?:数据)?坐标系|源投影|输入(?:数据)?坐标系|输入投影|计算投影|计算坐标系|目标投影|目标坐标系)"
    r"(?:[^,;。]{0,8}\d{4,6}|[,;。]|$)"
    r"|(?:源|输入):?[0-9]{4,6}"
    rf"|(?:源|输入|计算|目标)(?:数据)?(?:为|是|用|使用|采用|设为)?:?{_BARE}"
)


def has_competing_code(text: str) -> bool:
    """用于只允许一个共同投影的测绘需求。高程基准中的年份由调用方先分离。"""
    return any(
        _EXTRA_BEFORE.search(text[: item.start]) or _EXTRA_AFTER.match(text, item.end)
        for item in declarations(text)
    )


def split_vector(text: str) -> tuple[str, list[Declaration]] | None:
    """返回去除声明的原文和声明位置。编号不完整或存在候选时不保留部分结果。"""
    items = declarations(text)
    remaining = VECTOR_EPSG.sub(" ", text)
    if (
        "epsg" in remaining
        or _BARE_ROLE.search(remaining)
        or re.search(r"epsg:?\d+(?:或(?:者)?|/|到|至|~|和|以及)\d", text)
        or has_alternative(text)
    ):
        return None
    for i, item in enumerate(items):
        # 只查看两次声明之间的内容，避免将已识别的完整编号再次解释为裸编号。
        gap = text[items[i - 1].end if i else 0 : item.start]
        if _EXTRA_BEFORE.search(gap) or (i and _EITHER.fullmatch(gap)):
            return None
        if _EXTRA_AFTER.match(text, item.end):
            return None
    return remaining, items
