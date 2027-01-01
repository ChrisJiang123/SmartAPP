"""Full-grid validity counts. Percentages follow archive B ndvi_table and change_table."""

import math
from collections.abc import Sequence

from sa_spec import zh
from sa_spec.models import Issue, Json

NDVI = ("valid", "redInvalid", "nirInvalid", "bothInvalid", "zero", "unstable")
PAIR = ("valid", "beforeInvalid", "afterInvalid", "bothInvalid")


def _count(n: object) -> int:
    if type(n) is not int or n < 0:
        raise Issue("pixel_table")
    return n


def _table(stats: Json, total: int, keys: tuple[str, ...], pixel_area: float, digits: int) -> Json:
    counts = [_count(stats.get(k)) for k in keys]
    if _count(total) != sum(counts) or not counts[0]:
        raise Issue("pixel_table")
    if (
        type(pixel_area) not in (int, float)
        or not math.isfinite(pixel_area)
        or pixel_area <= 0
        or not math.isfinite(total * pixel_area)
    ):
        raise Issue("pixel_table")
    return {
        "total": total,
        "nodata": total - counts[0],
        "rows": [
            {
                "class": k,
                "pixels": n,
                "area_m2": round(n * pixel_area, 6),
                "grid_percent": round(100 * n / total, digits),
            }
            for k, n in zip(keys, counts, strict=True)
        ],
    }


_INVALID = ("red_only", "nir_only", "both", "zero_denominator", "unstable_denominator")


def partition(total: int, counts: Sequence[int]) -> Json:
    if len(counts) != len(NDVI) or sum(_count(n) for n in counts) != _count(total) or not counts[0]:
        raise Issue("pixel_table")
    return {
        "total": total,
        "valid": counts[0],
        "nodata": total - counts[0],
        "invalid": dict(zip(_INVALID, counts[1:], strict=True)),
    }


def rows(stats: Json) -> list[list[str | float]]:
    counts = [stats["valid"], *(stats["invalid"][k] for k in _INVALID)]
    if partition(stats["total"], counts) != stats or _count(stats["nodata"]) != sum(counts[1:]):
        raise Issue("pixel_table")
    return [
        [label, n, round(n * 100 / stats["total"], 4)]
        for label, n in zip(zh.NDVI_CLASSES, counts, strict=True)
    ]


def pixel_report(stats: Json, table: Json) -> list[list[str | float]]:
    """Compare the original six counters to the full-grid validity table in class order."""
    report = rows(partition(table["total"], [stats[k] for k in NDVI]))
    if len(table["rows"]) != len(report):
        raise Issue("pixel_table")
    for entry, line, key in zip(table["rows"], report, NDVI, strict=True):
        if entry["class"] != key or [entry["pixels"], entry["grid_percent"]] != line[1:]:
            raise Issue("pixel_table")
    return report


def rounding_losses(table: Json, pixel_area: float, extra: Sequence[int] = ()) -> list[str]:
    losses: list[str] = []
    # The archived six-place area columns can round a nonempty class down to zero.
    if any(row["pixels"] and row["area_m2"] == 0 for row in table["rows"]) or any(
        n and round(n * pixel_area, 6) == 0 for n in extra
    ):
        losses.append(zh.RASTER_SMALL_AREA.format(area=pixel_area))
    if any(
        0 < row["pixels"] < table["total"] and row["grid_percent"] in (0, 100) for row in table["rows"]
    ):
        losses.append(zh.RASTER_ROUNDED_SHARE)
    return losses


def ndvi_table(stats: Json, total: int, pixel_area: float) -> Json:
    if _count(stats.get("total")) != total:
        raise Issue("pixel_table")
    return _table(stats, total, NDVI, pixel_area, 4)


def change_partition(counts: Sequence[int], total: int, valid: int, pixel_area: float) -> Json:
    if len(counts) != len(PAIR) or counts[0] != _count(valid):
        raise Issue("pixel_table")
    return _table(dict(zip(PAIR, counts, strict=True)), total, PAIR, pixel_area, 6)


def change_metrics(changed: int, valid: int, total: int, area: float) -> tuple[Json, list[list[object]]]:
    """Format the two distinct denominators after counts have been reconciled."""
    rates = {
        "changedPercent": round(changed / valid * 100, 2),
        "validPercent": round(valid / total * 100, 2),
    }
    return rates, [
        [zh.CHANGE_AREA_LABEL, changed * area, "m²"],
        [zh.CHANGE_RATE_LABEL, rates["changedPercent"], "%"],
        [zh.CHANGE_COVER_LABEL, rates["validPercent"], "%"],
    ]


def change_table(stats: Json, total: int) -> Json:
    stable, increase, decrease, changed, invalid = (
        _count(stats.get(k)) for k in ("stable", "increase", "decrease", "changed", "invalid")
    )
    data = change_partition(
        [_count(stats.get(k)) for k in PAIR], total, stable + changed, stats.get("pixelArea", 0.0)
    )
    if (
        increase + decrease != changed
        or invalid != data["nodata"]
        or stats.get("area") != changed * stats["pixelArea"]
    ):
        raise Issue("pixel_table")
    return data
