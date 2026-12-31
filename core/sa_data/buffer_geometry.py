"""对已核对的米制图层做一次缓冲并集与逐块切分。保留原始精度供本次作业核对。"""

import math
from collections.abc import Iterable, Mapping
from typing import Any, NamedTuple

import shapely as sh  # type: ignore[import-untyped]
from sa_spec.models import Issue
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon  # type: ignore[import-untyped]


class ParcelPart(NamedTuple):
    key: str
    area: float
    covered: float
    remaining: float
    coverage: Any | None
    uncovered: Any | None


class Partition(NamedTuple):
    radius: float
    export_uncovered: bool
    zone: Any
    parts: tuple[ParcelPart, ...]
    area: float
    covered: float
    remaining: float
    outside: float


def polygon_parts(geom: Any) -> list[Any]:
    """只提取有面积的面。相切的点和共边的线不进入面积图层。"""
    if geom.is_empty or geom.area == 0:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, (MultiPolygon, GeometryCollection)):
        return [part for child in geom.geoms for part in polygon_parts(child)]
    return []


def remainder(total: float, covered: float) -> float:
    # 原有分区面积检查。只修正叠加分割产生且在原容差内的负尾差。
    if not (0 < total < math.inf and 0 <= covered <= total + max(1e-5, total * 1e-8)):
        raise Issue("balance")
    return max(0.0, total - covered)


def check_remainder(total: float, covered: float, remaining: float) -> None:
    if not math.isclose(remaining, remainder(total, covered), rel_tol=1e-8, abs_tol=1e-5):
        raise Issue("balance")


def _cut(key: str, parcel: Any, zone: Any, export: bool) -> ParcelPart:
    hit = parcel.intersection(zone)
    area = float(parcel.area)
    covered = float(hit.area)
    remaining = remainder(area, covered)
    coverage = MultiPolygon(polygon_parts(hit)) if covered > 0 else None
    if coverage is not None and (
        not coverage.is_valid or not math.isclose(coverage.area, covered, rel_tol=1e-8, abs_tol=1e-5)
    ):
        raise Issue("balance")
    uncovered = None
    if export:
        # 同一地块的全部剩余面仍对应同一编号。无面积交集时保留原地块。
        rest = parcel.difference(zone) if covered else parcel
        geom = MultiPolygon(polygon_parts(rest))
        if not geom.is_valid:
            raise Issue("balance")
        remaining = float(geom.area)
        check_remainder(area, covered, remaining)
        if remaining > 0:
            uncovered = geom
    return ParcelPart(key, area, covered, remaining, coverage, uncovered)


def buffer_zone(sites: Iterable[Any], radius: float) -> Any:
    if isinstance(radius, bool) or not 0 < radius < math.inf:
        raise Issue("params")
    buffers = [g.buffer(radius, quad_segs=64) for g in sites]
    if not buffers:
        raise Issue("params")
    zone = sh.union_all(buffers)
    if zone.is_empty or not zone.is_valid:
        raise Issue("params")
    return zone


def partition(
    sites: Iterable[Any],
    parcels: Mapping[str, Any],
    radius: float,
    *,
    export_uncovered: bool,
) -> Partition:
    """每象限 64 段。地块余量按块累加，地块外缓冲面积从并集扣除共同覆盖。"""
    if not parcels:
        raise Issue("params")
    zone = buffer_zone(sites, radius)
    # 索引与写出均沿用输入顺序。只保留不可变面和数值，避免写文件时改动核对依据。
    parts = tuple(_cut(key, g, zone, export_uncovered) for key, g in parcels.items())
    area = math.fsum(p.area for p in parts)
    covered = math.fsum(p.covered for p in parts)
    remaining = math.fsum(p.remaining for p in parts)
    outside = remainder(zone.area, covered)
    if not math.isclose(covered + remaining, area, rel_tol=1e-8, abs_tol=1e-5):
        raise Issue("balance")
    return Partition(radius, export_uncovered, zone, parts, area, covered, remaining, outside)
