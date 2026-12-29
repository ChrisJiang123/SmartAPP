"""缓冲半径的十进制换算。只识别完整的距离，不把数字后缀当成另一个半径。"""

import re
from decimal import Decimal

from sa_spec import zh

_DIGITS = "零一二三四五六七八九"
_PLACES = {"万": 10000, "千": 1000, "百": 100, "十": 10, "": 1}
_CN = _DIGITS + "〇两十百千万"
# 追问在原句上保留用户的数字与单位。正式解析会再次校验数字和量级。
NUMBER = rf"(?:\d+(?:\.\d+)?|[{_CN}]+(?:点[{_DIGITS}〇]+)?|半)"
UNIT = r"(?:千米|公里|米|k?m(?![a-z]))"
RAW_DISTANCE = rf"{NUMBER}\s*(?:个\s*)?{UNIT}(?:半(?!径))?"
# 匹配时先取完整的“千米”，避免把“十五千米”误读成中文位数。
_TOKEN = re.compile(rf"(?<![\d.{_CN}半])([\d{_CN}半][\d.{_CN}半点]*?)(?:个)?({UNIT})(半(?!径))?")
_AREA = re.compile(rf"[\d{_CN}半](?:平方|立方|平米|(?:[公千]?米|公里|k?m)\^?[23]|㎡)")


class AreaAsDistance(ValueError):
    """需要长度时提供了面积或体积。"""


def integer(text: str) -> int:
    if len(text) == 1 and text in _DIGITS:
        return _DIGITS.index(text)
    if text.startswith("十"):
        text = "一" + text
    value = 0
    previous: int | None = None
    while text:
        match = re.match(r"(零?)([一二三四五六七八九])([万千百十]?)", text)
        if not match:
            raise ValueError(zh.DISTANCE_AMBIGUOUS)
        place = _PLACES[match[3]]
        # “一百二”既可能指 102 又可能指 120。跳位必须用一个零。
        if previous is not None and place >= previous:
            raise ValueError(zh.DISTANCE_AMBIGUOUS)
        if bool(match[1]) != (previous is not None and previous > 10 * place):
            raise ValueError(zh.DISTANCE_AMBIGUOUS)
        value += _DIGITS.index(match[2]) * place
        previous = place
        text = text[match.end() :]
    return value


def _amount(text: str) -> Decimal:
    if len(text) > 18:
        raise ValueError(zh.DISTANCE_AMBIGUOUS)
    if text == "半":
        return Decimal("0.5")
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        return Decimal(text)
    if text.endswith("万") and re.fullmatch(r"\d+(?:\.\d+)?", text[:-1]):
        return Decimal(text[:-1]) * 10000
    text = text.replace("〇", "零").replace("两", "二")
    whole, point, part = text.partition("点")
    if not whole or (point and not part) or any(ch not in _DIGITS for ch in part):
        raise ValueError(zh.DISTANCE_AMBIGUOUS)
    fraction = "".join(str(_DIGITS.index(ch)) for ch in part)
    return Decimal(str(integer(whole)) + ("." + fraction if point else ""))


def _metres(match: re.Match[str]) -> str:
    number, unit, half = match.groups("")
    if unit == "千米" and "万" in number and "点" not in number:
        # 一万二千米的“千”是整数位，单位是米。
        number, unit = number + "千", "米"
    value = _amount(number)
    if half:
        if value <= 0 or value % 1 or "." in number or "点" in number:
            raise ValueError(zh.DISTANCE_AMBIGUOUS)
        value += Decimal("0.5")
    if unit in {"千米", "公里", "km"}:
        value *= 1000
    return format(value, "f") + "米"


def normalize(text: str) -> str:
    if _AREA.search(text):
        raise AreaAsDistance(zh.DISTANCE_AREA)
    if re.search(
        rf"[\d{_CN}半][+/×*÷分之]+[\d{_CN}半]|(?:半径|周边|周围|附近)(?:为|是|取)?点[{_CN}\d]"
        rf"|[\d{_CN}半](?:公裏|公裡|里|码|尺|丈|英寸|分米|公里每|米每)"
        r"|[十百千万](?:多|余|来|几)"
        r"|[壹贰叁肆伍陆柒捌玖拾佰仟萬億亿](?:公里|千米|米|km|m)"
        r"|(?:半径|周边|周围|附近)(?:为|取|是)?(?:米|公里|千米)|每(?:小时|秒|分钟)",
        text,
    ):
        raise ValueError(zh.DISTANCE_AMBIGUOUS)
    result = _TOKEN.sub(_metres, text)
    if re.search(
        rf"[{_CN}半](?:个)?(?:毫米|厘米|英里|公尺)|(?:半|多|几|数)(?:公里|千米|米)"
        rf"|\d米(?:{UNIT}|/(?![\d{_CN}半])|\^|[半\d{_CN}](?!径|个|处|号|级|类|条|家|座))"
        rf"|[{_CN}半](?:个)?(?:公里|千米|米|km|m)(?![a-z])",
        result,
    ):
        raise ValueError(zh.DISTANCE_AMBIGUOUS)
    return result


def phrase(text: str) -> str:
    match = _TOKEN.search(text)
    return match[0] if match else ""


def confirms_radius(text: str, offsets: list[int], raw: str, quote: str, value: object) -> bool:
    """Check the full token against the statement, then recover the untouched spelling."""
    for token in _TOKEN.finditer(text):
        if raw[offsets[token.start()] : offsets[token.end() - 1] + 1] != quote:
            continue
        if text[: token.start()].endswith(("-", "−", "负", "epsg:", "epsg")):
            continue
        if re.match(r"(?:每|\^?[23]|半(?!径)|/(?:秒|小时|s|h))", text[token.end() :]):
            continue
        try:
            if float(normalize(token[0]).removesuffix("米")) == value:
                return True
        except ValueError:
            continue
    return False
