"""Explicit E/N axis order for 2D CGCS2000 point sets."""

from dataclasses import dataclass
from math import hypot, isfinite

from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError
from sa_spec.models import Issue

from sa_crs.plane import check_extent, check_locations, to_geo


@dataclass(frozen=True, slots=True)
class EN:
    east: float
    north: float


def projected_code(meridian: int, prefix: bool) -> int:
    if meridian % 3 or not 75 <= meridian <= 135:
        raise Issue("band")
    return (4513 if prefix else 4534) + meridian // 3 - 25


def projection_parameters(code: int) -> tuple[int, bool]:
    if not 4513 <= code <= 4554:
        raise Issue("target_code")
    with_zone = code <= 4533
    first = 4513 if with_zone else 4534
    return (25 + code - first) * 3, with_zone


def _check(code: int, coordinates: list[EN]) -> None:
    if not coordinates:
        raise Issue("empty")
    if code in (4490, 4326):
        if any(abs(p.east) <= 90 and 90 < abs(p.north) <= 180 for p in coordinates):
            raise Issue("axes")
        if any(abs(p.east) > 180 or abs(p.north) > 90 for p in coordinates):
            raise Issue("degrees")
    elif code != 3857:
        prefix = code - 4513 + 25 if code <= 4533 else 0
        for p in coordinates:
            if abs(p.east) <= 180 and abs(p.north) <= 90:
                raise Issue("metres")
            if int(p.east // 1_000_000) != prefix:
                if int(p.north // 1_000_000) == prefix:
                    try:
                        check_extent(code, (p.north, p.east, p.north, p.east))
                    except (Issue, ProjError):
                        pass
                    else:
                        raise Issue("projected_axes")
                raise Issue("prefix")
    try:
        check_locations(code, [p.east for p in coordinates], [p.north for p in coordinates])
    except (Issue, ProjError) as exc:
        raise Issue("web_extent" if code == 3857 else "source_extent") from exc


def project_points(source: int, target: int, points: list[EN]) -> tuple[list[EN], float]:
    if target in (3857, 4326):
        if source not in (3857, 4326):
            raise Issue("web_datum")
    elif to_geo(source) != 4490 or to_geo(target) != 4490:
        raise Issue("datum")
    try:
        _check(source, points)
        forward = Transformer.from_crs(source, target, always_xy=True, allow_ballpark=False)
        inverse = Transformer.from_crs(target, source, always_xy=True, allow_ballpark=False)
        geod = CRS.from_epsg(to_geo(source)).get_geod()
        if geod is None:
            raise Issue("crs")
        output: list[EN] = []
        maximum = 0.0
        for point in points:
            e, n = forward.transform(point.east, point.north, errcheck=True)
            back_e, back_n = inverse.transform(e, n, errcheck=True)
            if source in (4490, 4326):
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
            raise Issue("web_extent" if target == 3857 else "band") from exc
        return output, maximum * 1000
    except ProjError as exc:
        raise Issue("crs") from exc
