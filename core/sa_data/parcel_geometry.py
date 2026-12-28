"""Validate each original boundary before GEOS can close rings or omit empty parts."""

import math
from typing import Any, NoReturn

import shapely as sh  # type: ignore[import-untyped]
from sa_spec import zh
from sa_spec.models import DetailedIssue, Json
from shapely.geometry import shape  # type: ignore[import-untyped]

# Archive B parcel_geometry.MAX_VERTICES, a resource bound per feature, including holes.
MAX_VERTICES = 100_000


def polygon(geom: Json, name: str, position: int) -> Any:
    def fail(reason: str) -> NoReturn:
        raise DetailedIssue(
            "geometry", zh.FEATURE_ERROR.format(name=name, position=position, reason=reason)
        )

    multi = geom["type"] == "MultiPolygon"
    coords = geom.get("coordinates")
    if not isinstance(coords, list) or not coords:
        fail(zh.FACE_EMPTY)
    total = 0
    for part, rings in enumerate(coords if multi else [coords], 1):
        label = zh.FACE_PART.format(part=part) if multi else ""
        if not isinstance(rings, list) or not rings:
            fail(label + zh.FACE_EMPTY)
        for index, ring in enumerate(rings):
            where = label + (zh.FACE_HOLE.format(hole=index) if index else zh.FACE_OUTER)
            if not isinstance(ring, list) or not ring:
                fail(where + zh.RING_EMPTY)
            total += len(ring)
            if total > MAX_VERTICES:
                fail(zh.FACE_LIMIT.format(limit=MAX_VERTICES))
            if len(ring) < 4:
                fail(where + zh.RING_SHORT)
            for i, point in enumerate(ring, 1):
                vertex = where + zh.RING_VERTEX.format(vertex=i)
                if not isinstance(point, list) or len(point) != 2:
                    fail(vertex + zh.VERTEX_DIM)
                if not all(type(value) in (float, int) for value in point):
                    fail(vertex + zh.VERTEX_VALUE)
                try:
                    finite = all(math.isfinite(value) for value in point)
                except OverflowError:
                    finite = False
                if not finite:
                    fail(vertex + zh.VERTEX_VALUE)
            if ring[0] != ring[-1]:
                fail(where + zh.RING_OPEN)
    try:
        item = shape(geom)
        if item.is_empty:
            fail(zh.FACE_EMPTY)
        if not item.is_valid:
            fail(topology(item))
    except sh.errors.GEOSException:
        fail(zh.FACE_INVALID)
    return item


def topology(item: Any) -> str:
    # Some GEOS diagnostics carry coordinates. Only report a translated category.
    category = str(sh.is_valid_reason(item)).partition("[")[0].strip()
    return zh.FACE_PROBLEMS.get(category, zh.FACE_INVALID)


def overlap(items: list[Any], name: str) -> str | None:
    index = sh.STRtree(items)
    for i, geom in enumerate(items):
        for j in sorted(int(n) for n in index.query(geom) if n > i):
            try:
                collision = geom.relate_pattern(items[j], "T********")
            except sh.errors.GEOSException:
                raise DetailedIssue(
                    "geometry", zh.OVERLAP_UNKNOWN.format(name=name, first=i + 1, second=j + 1)
                ) from None
            if collision:
                label = zh.OVERLAP_PACKAGE if name.lower().endswith(".gpkg") else zh.OVERLAP_POSITION
                return label.format(name=name, first=i + 1, second=j + 1)
    return None
