"""Full-grid validity counts. Percentages follow archive B ndvi_table and change_table."""

import math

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


def ndvi_table(stats: Json, total: int, pixel_area: float) -> Json:
    if _count(stats.get("total")) != total:
        raise Issue("pixel_table")
    return _table(stats, total, NDVI, pixel_area, 4)


def change_table(stats: Json, total: int) -> Json:
    data = _table(stats, total, PAIR, stats.get("pixelArea", 0.0), 6)
    stable, increase, decrease, changed, invalid = (
        _count(stats.get(k)) for k in ("stable", "increase", "decrease", "changed", "invalid")
    )
    if (
        increase + decrease != changed
        or stable + changed != stats["valid"]
        or invalid != data["nodata"]
        or stats.get("area") != changed * stats["pixelArea"]
    ):
        raise Issue("pixel_table")
    return data
