"""缓冲工艺的面积显示单位。首句与连续修改共用单位词表。"""

import re
from typing import Final

from sa_spec.area import AreaBalance, AreaUnit, balance_lines, convert

__all__ = [
    "CHOICES",
    "DEFAULT",
    "UNIT_PATTERN",
    "AreaBalance",
    "AreaUnit",
    "balance_lines",
    "canonical_unit",
    "convert",
    "extract",
    "revision",
]

DEFAULT: Final[AreaUnit] = "平方米"
CHOICES: list[AreaUnit] = [DEFAULT, "亩", "公顷", "平方公里"]
_UNITS: dict[str, AreaUnit] = {name: name for name in CHOICES}
_UNITS.update({"平方千米": "平方公里", "km2": "平方公里", "ha": "公顷", "m2": DEFAULT})
UNIT_PATTERN = re.compile(r"平方米|平方公里|平方千米|公顷|亩|(?<![a-z])(?:k?m\^?2|ha)(?![a-z\d])")
# 只接受完整的显示指示。保留数字、筛选条件、文件改写要求和未绑定的单位供规划器拒绝。
_PREFIX = re.compile(
    r"(?:面积(?:\(|换算成|换算为)?|"
    r"(?:^|[,。;]|缓冲区?|面积|覆盖|结果|报告)(?:并|请)?(?P<label>单位(?:为|是|用|:)?|按|以|用))$"
)
_SUFFIX = re.compile(
    r"(?P<verb>为单位|表示|计量|计|(?:为单位)?(?:展示|显示|输出|统计|计算)(?:(?:地块)?(?:未?覆盖)?面积)?)?"
    r"\)?(?=$|[,。;])"
)
_FILE_CONTEXT = re.compile(r"csv(?!点表)|gpkg|geopackage|文件|字段|改写|另存")
_UNSUPPORTED_CONTEXT = re.compile(
    r"筛选|过滤|阈值|超过|低于|高于|以上|以下|至多|仅要"
    r"|排名|排序|前[零一二三四五六七八九两十百千万\d]+|最大|最小|小数|舍入|取整|按比例"
)


def canonical_unit(token: str) -> AreaUnit:
    """接收 UNIT_PATTERN 已匹配的规范化单位。"""
    return _UNITS[token.replace("^", "")]


def extract(text: str, *, whole_clause: bool = False) -> tuple[str, AreaUnit | None]:
    """仅处理已规范化的中文缓冲需求。失败时原句交由通用单位与距离校验。"""
    matches = list(UNIT_PATTERN.finditer(text))
    if len(matches) != 1:
        return text, None
    token = matches[0]
    start, end = token.span()
    prefix = _PREFIX.search(text[:start])
    suffix = _SUFFIX.match(text[end:])
    if not prefix or not suffix:
        return text, None
    if prefix["label"] in ("按", "以", "用") and not suffix["verb"]:
        return text, None
    if prefix[0].endswith("(") != suffix[0].endswith(")"):
        return text, None
    unit = canonical_unit(token[0])
    if _UNSUPPORTED_CONTEXT.search(text) or (unit != DEFAULT and _FILE_CONTEXT.search(text)):
        return text, None
    # 留分隔符，避免前后数字在删去单位后被拼接。
    if whole_clause:
        return text[: prefix.start()] + "," + text[end + suffix.end() :], unit
    return text[:start] + "," + text[end:], unit


_START = r"(?:请)?(?:帮我)?(?:再)?"
_END = (
    r"(?:[,，。]?(?:其他|其它|其余)(?:条件|参数)?(?:不变|保持不变))?"
    r"(?:[,，。]?(?P<rerun>重新统计|重新计算|重算|再算一次|重新运行))?"
    r"[。.!！]?"
)
_AREA = re.compile(
    _START + r"(?:(?:把|将)?(?:(?:刚才|当前|上次)的)?(?:覆盖)?面积(?:显示)?(?:单位)?)?"
    r"(?:改用|改成|改为|改回|切换到|切换为|换成|换为|换算成|换算为|设为|调整为|显示为|按|用|以)"
    rf"(?P<unit>{UNIT_PATTERN.pattern})"
    r"(?:为单位)?(?:显示|展示|表示|统计)?" + _END
)


def revision(text: str) -> AreaUnit | None:
    match = _AREA.fullmatch(text)
    return canonical_unit(match["unit"]) if match else None
