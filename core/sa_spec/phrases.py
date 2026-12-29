"""Original text offsets and field boundaries shared by parsing and parameter audits."""

import re
import unicodedata

from sa_spec.distance import confirms_radius

# 只接受紧邻 EPSG 的角色。两个编号的先后顺序不代表转换方向。
VECTOR_EPSG = re.compile(
    r"(?:(?:(?P<source>(?:源|输入)(?:数据)?(?:坐标系|投影)?)"
    r"|(?P<target>(?:计算|目标)(?:坐标系|投影)?)|(?P<shared>按|同用))"
    r"(?:为|是|用|使用|采用|设为)?:?)?"
    r"epsg:?(?P<code>[1-9][0-9]{3,5})"
    r"(?!\d|\.\d|公里|千米|米|(?!(?:csv|geojson|geopackage))[a-z])"
)


# A bare band number must start a clause. Never take a suffix of a code or threshold.
BAND = r"(?:第([1-9]\d{0,4})(?:层|波段)|波段([1-9]\d{0,4})|(?:^|(?<=,))([1-9]\d{0,4})波段)"
LIMIT = r"(?:(?:绝对)?差值?|变化)?阈值(?:设置为|设为|为|取|是|改成|改为|:)?(\d+(?:\.\d+)?)"


def fragments(text: str) -> tuple[str, list[int]]:
    # Retain offsets so a full-width number or spaced EPSG survives a round trip.
    chars, positions = [], []
    for index, char in enumerate(text):
        for token in unicodedata.normalize("NFKC", char).lower():
            if not token.isspace():
                chars.append(token)
                positions.append(index)
    return "".join(chars), positions


def confirms_number(name: str, value: object, quote: str, raw: str) -> bool:
    if name == "radius":
        text, offsets = fragments(raw)
        # A projection answer can end a turn just before the separate distance answer.
        for code in re.finditer(r"epsg:?([1-9]\d{3,5})", text):
            for end in range(code.end(), code.start(1) + 3, -1):
                if end < len(text) and "\n" in raw[offsets[end - 1] + 1 : offsets[end]]:
                    text = text[: end - 1] + "," + text[end:]
                    break
        return confirms_radius(text, offsets, raw, quote, value)
    if name not in ("band", "threshold"):
        return True
    pattern = BAND if name == "band" else LIMIT
    # A single turn may contain several submissions, stored on separate lines.
    parts = (raw, *raw.splitlines()) if name == "band" and "\n" in raw else (raw,)
    for part in parts:
        clean, indices = fragments(part)
        for found in re.finditer(pattern, clean):
            if found.end() < len(clean) and re.match(r"[\d.]", clean[found.end()]):
                continue
            if part[indices[found.start()] : indices[found.end() - 1] + 1] != quote:
                continue
            number = next(v for v in found.groups() if v is not None)
            if float(number) == value:
                return True
    return False
