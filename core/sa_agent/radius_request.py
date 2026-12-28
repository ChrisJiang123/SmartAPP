"""Validate a single buffer radius or ask with exact fragments of the original request."""

import re
from decimal import Decimal

from sa_spec.models import BUFFER_MAX, BUFFER_MIN, Issue

from sa_agent.distance import NUMBER, RAW_DISTANCE, normalize
from sa_agent.origins import fragments

LENGTH = rf"(?:\d+(?:\.\d+)?万米|{RAW_DISTANCE})"
PAIR = re.compile(rf"(?<![\d.])({LENGTH})(?:或者|还是|或|/|、|和)({LENGTH})")
TERM = r"(?:缓冲(?:区的?)?)?(?:半径|距离)(?:为|是|取|设为|:)?"
BARE = re.compile(rf"(?:{TERM}|周边|周围|附近|缓冲区?)({NUMBER})(?=$|[,。;、]|的?缓冲|做|范围内|与|并)")


def metres(token: str) -> str:
    try:
        normalized = normalize(token)
    except ValueError as exc:
        raise Issue("number") from exc
    if not re.fullmatch(r"\d+(?:\.\d+)?米", normalized):
        raise Issue("number")
    raw = normalized[:-1]
    value = Decimal(raw)
    if not Decimal(str(BUFFER_MIN)) <= value <= Decimal(str(BUFFER_MAX)):
        raise Issue("radius_range")
    return (raw.rstrip("0").rstrip(".") if "." in raw else raw) + "米"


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
