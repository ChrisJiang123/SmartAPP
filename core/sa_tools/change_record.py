"""Check early change-map counts against the dimensions of the original grid."""

from sa_spec.models import Issue, Json

from sa_tools.stored_json import stored_number


def _positive(row: Json, key: str) -> int:
    value = row.get(key)
    if type(value) is not int or value <= 0:
        raise Issue("integrity")
    return value


def check_legacy_change(result: Json) -> None:
    from sa_data.pixel_table import change_table

    stats = result.get("stats")
    if not isinstance(stats, dict):
        raise Issue("integrity")
    total = _positive(result, "width") * _positive(result, "height")
    if _positive(stats, "windows") > total:
        raise Issue("integrity")
    changed = result.get("count")
    if type(changed) is not int or changed != stats.get("changed"):
        raise Issue("integrity")
    # Equal numeric values alone would also accept true in place of 1 m².
    stored_number(stats, "area")
    try:
        # The original results already recorded all four validity classes,
        # even before the full-grid table was saved with the preview.
        change_table(stats, total)
    except (ValueError, TypeError, OverflowError) as exc:
        raise Issue("integrity") from exc
