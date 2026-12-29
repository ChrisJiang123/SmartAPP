"""Only record paths and positions in diagnostics, never the original identifiers."""

from sa_spec import zh
from sa_spec.models import Json


def source(row: Json, position: int) -> tuple[object, str]:
    # An explicit null must fail validation, even when a secondary field exists.
    if "id" in row:
        return row["id"], "id"
    props = row.get("properties") or {}
    for key in ("id", "编号", "name"):
        if key in props:
            return props[key], "properties." + key
    return position, "position"


def conflict(keys: list[str], generated: list[int]) -> Json | None:
    positions: dict[str, int] = {}
    for index, value in enumerate(keys, 1):
        first = positions.setdefault(value, index)
        if first == index:
            continue
        result: Json = {"order": "features", "position": first, "related_position": index}
        for i in (first, index):
            if i in generated:
                result["default_position"] = i
                break
        return result
    return None


def describe(name: str, match: Json) -> str:
    detail = zh.ID_CONFLICT.format(name=name, first=match["position"], second=match["related_position"])
    if "default_position" in match:
        detail += zh.ID_POSITION.format(position=match["default_position"])
    return detail
