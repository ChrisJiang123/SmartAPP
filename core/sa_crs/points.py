"""Explicit E/N axis order for 2D CGCS2000 point sets."""

from dataclasses import dataclass
from math import hypot, isfinite

from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError
from sa_spec.models import Issue

from sa_crs.plane import check_extent, to_geo


@dataclass(frozen=True, slots=True)
class EN:
    east: float
    north: float


def projected_code(meridian: int, prefix: bool) -> int:
    if meridian % 3 or not 75 <= meridian <= 135:
        raise Issue("band")
    return (4513 if prefix else 4534) + meridian // 3 - 25


def _check(code: int, coordinates: list[EN]) -> None:
    if not coordinates:
        raise Issue("empty")
    if code == 4490:
        if any(abs(p.east) <= 90 and 90 < abs(p.north) <= 180 for p in coordinates):
            raise Issue("axes")
    else:
        prefix = code - 4513 + 25 if code <= 4533 else 0
        if any(int(p.east // 1_000_000) != prefix for p in coordinates):
            raise Issue("prefix")
    east = [p.east for p in coordinates]
    north = [p.north for p in coordinates]
    check_extent(code, (min(east), min(north), max(east), max(north)))


def project_points(source: int, target: int, points: list[EN]) -> tuple[list[EN], float]:
    if to_geo(source) != 4490 or to_geo(target) != 4490:
        raise Issue("datum")
    try:
        _check(source, points)
        forward = Transformer.from_crs(source, target, always_xy=True, allow_ballpark=False)
        inverse = Transformer.from_crs(target, source, always_xy=True, allow_ballpark=False)
        geod = CRS.from_epsg(4490).get_geod()
        if geod is None:
            raise Issue("crs")
        output: list[EN] = []
        maximum = 0.0
        for point in points:
            e, n = forward.transform(point.east, point.north, errcheck=True)
            back_e, back_n = inverse.transform(e, n, errcheck=True)
            if source == 4490:
                _, _, delta = geod.inv(point.east, point.north, back_e, back_n)
            else:
                delta = hypot(point.east - back_e, point.north - back_n)
            if not all(isfinite(x) for x in (e, n, delta)):
                raise Issue("crs")
            maximum = max(maximum, delta)
            output.append(EN(e, n))
        try:
            _check(target, output)
        except Issue as exc:
            raise Issue("band") from exc
        return output, maximum * 1000
    except ProjError as exc:
        raise Issue("crs") from exc
