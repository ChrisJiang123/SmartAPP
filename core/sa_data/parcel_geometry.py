"""Validate each original boundary before GEOS can close rings or omit empty parts."""

import math
from itertools import batched
from typing import Any, NoReturn

import shapely as sh  # type: ignore[import-untyped]
from sa_spec import zh
from sa_spec.models import DetailedIssue, Json
from shapely.geometry import shape  # type: ignore[import-untyped]

from sa_data import memory

# The former archive B limit now bounds one coordinate check, not a feature.
VERTICES_PER_BLOCK = 100_000


def vertex_issue(point: object) -> str | None:
    """Describe the first offending axis without passing through raw input."""
    if not isinstance(point, list) or len(point) != 2:
        return zh.VERTEX_DIM
    for index, value in enumerate(point):
        if type(value) not in (float, int):
            return zh.VERTEX_TYPE.format(axis=zh.VERTEX_AXES[index])
        try:
            if not math.isfinite(value):
                return zh.VERTEX_NONFINITE.format(axis=zh.VERTEX_AXES[index])
        except OverflowError:
            return zh.VERTEX_OVERFLOW.format(axis=zh.VERTEX_AXES[index])
    return None


def polygon(geom: Json, name: str, position: int) -> Any:
    total = 0
    ring_count = 0

    def fail(reason: str) -> NoReturn:
        if total > VERTICES_PER_BLOCK:
            reason += zh.FACE_BATCHED.format(block=VERTICES_PER_BLOCK)
        raise DetailedIssue(
            "geometry", zh.FEATURE_ERROR.format(name=name, position=position, reason=reason)
        )

    multi = geom["type"] == "MultiPolygon"
    coords = geom.get("coordinates")
    if not isinstance(coords, list) or not coords:
        fail(zh.FACE_EMPTY)
    for part, rings in enumerate(coords if multi else [coords], 1):
        label = zh.FACE_PART.format(part=part) if multi else ""
        if not isinstance(rings, list) or not rings:
            fail(label + zh.FACE_EMPTY)
        for index, ring in enumerate(rings):
            where = label + (zh.FACE_HOLE.format(hole=index) if index else zh.FACE_OUTER)
            if not isinstance(ring, list) or not ring:
                fail(where + zh.RING_EMPTY)
            total += len(ring)
            ring_count += 1
            if len(ring) < 4:
                fail(where + zh.RING_SHORT)
            for start, block in enumerate(batched(ring, VERTICES_PER_BLOCK)):
                for i, point in enumerate(block, start * VERTICES_PER_BLOCK + 1):
                    if reason := vertex_issue(point):
                        fail(where + zh.RING_VERTEX.format(vertex=i) + reason)
            if ring[0] != ring[-1]:
                fail(where + zh.RING_OPEN)
    if total > VERTICES_PER_BLOCK:
        # See the measured Windows working sets in the migration report.
        # Include the native geometry and transient coordinate lists.
        needed = 256 * total + 4096 * ring_count
        try:
            free = memory.available()
        except OSError:
            fail(zh.FACE_MEMORY_UNKNOWN)
        if free < needed:
            fail(zh.FACE_MEMORY.format(needed=needed, free=free))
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
    try:
        index = sh.STRtree(items)
    except sh.errors.GEOSException:
        raise DetailedIssue("geometry", zh.OVERLAP_BUILD.format(name=name)) from None
    for i, geom in enumerate(items):
        try:
            candidates = sorted(int(n) for n in index.query(geom) if n > i)
        except sh.errors.GEOSException:
            label = zh.OVERLAP_QUERY_PACKAGE if name.lower().endswith(".gpkg") else zh.OVERLAP_QUERY
            raise DetailedIssue("geometry", label.format(name=name, first=i + 1)) from None
        for j in candidates:
            try:
                collision = geom.relate_pattern(items[j], "T********")
            except sh.errors.GEOSException:
                label = (
                    zh.OVERLAP_UNKNOWN_PACKAGE if name.lower().endswith(".gpkg") else zh.OVERLAP_UNKNOWN
                )
                raise DetailedIssue(
                    "geometry", label.format(name=name, first=i + 1, second=j + 1)
                ) from None
            if collision:
                label = zh.OVERLAP_PACKAGE if name.lower().endswith(".gpkg") else zh.OVERLAP_POSITION
                return label.format(name=name, first=i + 1, second=j + 1)
    return None
