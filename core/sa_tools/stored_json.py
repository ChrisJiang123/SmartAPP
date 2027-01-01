"""Read persisted JSON consistently before displaying, checking or reusing it."""

import json
import math
from typing import Any

from sa_spec.models import Issue, Json
from sa_spec.settings import unique_object


def stored_positive(row: Json, key: str) -> int:
    value = row.get(key)
    if type(value) is not int or value <= 0:
        raise Issue("integrity")
    return value


def stored_number(row: Json, key: str) -> float:
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Issue("integrity")
    try:
        number = float(value)
    except OverflowError:
        raise Issue("integrity") from None
    if not math.isfinite(number) or number != value:
        raise Issue("integrity")
    return number


def _number(literal: str) -> float:
    value = float(literal)
    if not math.isfinite(value):
        raise ValueError
    return value


def read_record(raw: str) -> Any:
    if not isinstance(raw, str):
        raise TypeError
    try:
        record = json.loads(
            raw, object_pairs_hook=unique_object, parse_constant=_number, parse_float=_number
        )
        # SQLite TEXT is UTF-8. Escaped surrogate pairs also need to survive
        # encoding the decoded keys and strings for the desktop API.
        if r"\uD" in raw or r"\ud" in raw:
            json.dumps(record, ensure_ascii=False, allow_nan=False).encode("utf-8")
        return record
    except RecursionError as exc:
        raise ValueError from exc
