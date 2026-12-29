"""Validate a single buffer radius or ask with exact fragments of the original request."""

import re
from decimal import Decimal

from sa_spec import zh
from sa_spec.models import BUFFER_MAX, BUFFER_MIN, Issue

from sa_agent.distance import NUMBER, RAW_DISTANCE, normalize
from sa_agent.origins import fragments

LENGTH = rf"(?:\d+(?:\.\d+)?万米|{RAW_DISTANCE})"
PAIR = re.compile(rf"(?<![\d.])({LENGTH})(?:或者|还是|或|/|、|和)({LENGTH})")
TERM = r"(?:缓冲(?:区的?)?)?(?:半径|距离)(?:为|是|取|设为|:)?"
BARE = re.compile(rf"(?:{TERM}|周边|周围|附近|缓冲区?)({NUMBER})(?=$|[,。;、]|的?缓冲|做|范围内|与|并)")


# Archived buffer template, in metres. Only used when a radius is delegated.
BUFFER_PRESET = 300.0
_DELEGATE = r"(?:由|请)?你(?:来)?定"
_RADIUS = r"(?:缓冲(?:区的?)?)?(?:半径|距离)"
REQUEST_PRESET = re.compile(rf"(?:{_RADIUS}:?{_DELEGATE}|{_DELEGATE}{_RADIUS})")


def delegation(rest: str) -> tuple[str, bool]:
    """Remove only a complete, standalone clause. Keep other conditions for validation."""
    parts = rest.split(",")
    choices = [p for p in parts if REQUEST_PRESET.fullmatch(p) or p == "你定"]
    if len(choices) != 1:
        raise Issue("radius_conflict")
    parts.remove(choices[0])
    remainder = ",".join(parts)
    if re.search(r"半径|距离|你定|你来定", remainder) or re.search(
        rf"{NUMBER}|{RAW_DISTANCE}", remainder
    ):
        raise Issue("radius_conflict")
    return remainder, choices[0] != "你定"


def check_declaration(text: str) -> None:
    """Refuse other dimensions and unresolved statements before extracting a value."""
    for clause in text.split(","):
        if (
            re.search("坐标系|投影|epsg", clause)
            and re.search("你(?:来)?定|你决定|缺失|未知|不清楚|不知道", clause)
            and not re.search("半径|距离", clause)
        ):
            raise Issue("grid_roles")
    if re.search(r"直[径徑]|周长|宽|diameter|[φ⌀]", text):
        raise Issue("radius_dimension")
    if text.count("半径") > 1 and "待定" in text:
        raise Issue("radius_conflict")
    if re.search(
        r"未知|待定|待确认|核实|没确定|未确定|不清楚|不知道|可能|左右|未填|另定|随便"
        r"|不能用|并非|别用|约|应该|上下",
        text,
    ):
        raise Issue("radius_unclear")


def residual_reason(rest: str) -> str:
    """Describe a rejected remainder without accepting incomplete alternatives."""
    if re.search(r"单位|按(?:公里|千米|米)算|改为|改用|另一|另用|备选|或|还是|到|至|~", rest):
        return "radius_conflict"
    return "scope"


def _raw_metres(token: str) -> str:
    try:
        normalized = normalize(token)
    except ValueError as exc:
        raise Issue("number") from exc
    if not re.fullmatch(r"\d+(?:\.\d+)?米", normalized):
        raise Issue("number")
    return normalized[:-1]


def metres(token: str) -> str:
    raw = _raw_metres(token)
    value = Decimal(raw)
    if not Decimal(str(BUFFER_MIN)) <= value <= Decimal(str(BUFFER_MAX)):
        raise Issue("radius_range")
    return (raw.rstrip("0").rstrip(".") if "." in raw else raw) + "米"


def alternatives(tokens: tuple[str, ...]) -> list[str]:
    available: dict[str, None] = {}
    for token in tokens:
        if Decimal(_raw_metres(token)) > Decimal(str(BUFFER_MAX)):
            continue
        available[metres(token)] = None
    if not available:
        raise Issue("radius_range")
    return list(available)


def excluded(raw: str) -> str | None:
    text, indices = fragments(raw)
    if pair := PAIR.search(text):
        for i in (1, 2):
            if Decimal(_raw_metres(pair[i])) > Decimal(str(BUFFER_MAX)):
                return raw[indices[pair.start(i)] : indices[pair.end(i) - 1] + 1]
    return None


def missing_unit(number: str) -> list[str]:
    values = []
    for unit in ("米", "公里"):
        try:
            values.append(metres(number + unit))
        except Issue as exc:
            if str(exc) != "radius_range":
                raise
    if not values:
        raise Issue("radius_range")
    return values


def labels(raw: str, options: list[str]) -> list[str]:
    text, indices = fragments(raw)
    if options == [zh.PRESET_REPLY]:
        return [zh.PRESET_OPTION]
    if pair := PAIR.search(text):
        supplied = [raw[indices[pair.start(i)] : indices[pair.end(i) - 1] + 1] for i in (1, 2)]
    elif missing := BARE.search(text):
        token = raw[indices[missing.start(1)] : indices[missing.end(1) - 1] + 1]
        supplied = [token + unit for unit in ("米", "公里")]
    else:
        return options
    # The labels are executable replies. Check each one against the parsed value first.
    originals: dict[str, str] = {}
    for item in supplied:
        try:
            originals.setdefault(metres(fragments(item)[0]), item)
        except Issue:
            continue
    return [originals.get(value, value) for value in options]
