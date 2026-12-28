"""Candidate strips intersected with the authority's area of use."""

from collections.abc import Sequence
from math import degrees, isfinite, radians
from typing import Literal

from pyproj import CRS

from sa_crs.points import EN, projected_code

type Limits = tuple[float, float, float, float]


def _clip(registered: Limits, strip: Limits) -> Limits:
    if not all(type(x) in (float, int) and isfinite(x) for x in registered):
        raise ValueError
    w, s, e, n = registered
    if not -180 <= w < e <= 180 or not -90 <= s < n <= 90:
        raise ValueError
    left, bottom, right, top = strip
    result = (max(w, left), max(s, bottom), min(e, right), min(n, top))
    if result[0] >= result[2] or result[1] >= result[3]:
        raise ValueError
    return result


def three_degree_limits(registered: Limits, *, central_meridian_deg: int) -> Limits:
    cm = central_meridian_deg
    if type(cm) is not int or not 75 <= cm <= 135 or cm % 3:
        raise ValueError
    return _clip(registered, (cm - 1.5, -90, cm + 1.5, 90))


def six_degree_limits(registered: Limits, *, central_meridian_deg: int) -> Limits:
    cm = central_meridian_deg
    if type(cm) is not int or not 75 <= cm <= 135 or cm % 6 != 3:
        raise ValueError
    return _clip(registered, (cm - 3, -90, cm + 3, 90))


def utm_limits(registered: Limits, *, zone: int, hemisphere: Literal["N", "S"]) -> Limits:
    if type(zone) is not int or not 1 <= zone <= 60 or hemisphere not in ("N", "S"):
        raise ValueError
    east = zone * 6 - 180
    south, north = (0, 84) if hemisphere == "N" else (-80, 0)
    return _clip(registered, (east - 6, south, east, north))


def strictly_inside(bounds: Sequence[float], limits: Limits) -> bool:
    w, s, e, n = bounds
    return limits[0] < w <= e < limits[2] and limits[1] < s <= n < limits[3]


def candidate(points: list[EN], *, width: Literal[3, 6] = 3) -> int | None:
    if not points:
        return None
    east = [p.east for p in points]
    north = [p.north for p in points]
    bounds = min(east), min(north), max(east), max(north)
    # A single point suffices to identify the only possible strip. Check all the others too.
    cm = 6 * int(east[0] // 6) + 3 if width == 6 else 3 * round(east[0] / 3)
    if not 75 <= cm <= 135:
        return None
    area = CRS.from_epsg(projected_code(cm, False, width)).area_of_use
    if area is None:
        return None
    clip = six_degree_limits if width == 6 else three_degree_limits
    limits = clip(area.bounds, central_meridian_deg=cm)
    # PROJ's inverse uses radians. The exact central meridian of a three-degree
    # source can be a six-degree boundary (114° becomes 114.00000000000001°).
    west, south, right, top = limits
    converted = (
        degrees(radians(west)),
        degrees(radians(south)),
        degrees(radians(right)),
        degrees(radians(top)),
    )
    return cm if strictly_inside(bounds, limits) and strictly_inside(bounds, converted) else None
