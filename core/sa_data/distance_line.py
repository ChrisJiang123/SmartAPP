"""Cross-check a projected map distance and return one pair of closest positions."""

from __future__ import annotations

import math
from typing import Any

import shapely as sh  # type: ignore[import-untyped]
from sa_spec.models import Issue, Json

from sa_data.buffer_geometry import check_remainder, polygon_parts, remainder
from sa_data.parcels import read_geometry


def _read(geometry: object, number: int) -> Any:
    return read_geometry({"type": "Feature", "geometry": geometry}, "", number)


def _endpoint(coords: tuple[float, ...]) -> Json:
    east, north = coords
    if not math.isfinite(east) or not math.isfinite(north):
        raise Issue("integrity")
    return {"east": east, "north": north}


def _surface(geometry: object, number: int) -> Any:
    shape = _read(geometry, number)
    if shape.geom_type not in ("Polygon", "MultiPolygon"):
        raise Issue("integrity")
    return shape


def _check_coverage(feature: Json, row: Json, parcel: Any, zone: Any) -> None:
    # Reuse the saved projected zone. Earlier versions also intersected
    # in this order and discarded isolated points and edges on the map.
    cut = parcel.intersection(zone)
    if cut.area != row["covered"]:
        raise Issue("integrity")
    if row["covered"] > 0:
        saved = _surface(feature.get("coverage"), 1)
        if not saved.equals(sh.union_all(polygon_parts(cut))):
            raise Issue("integrity")


def _has_uncovered_export(result: Json, row: Json, parcel: Any, zone: Any) -> bool:
    """Verify both generations of the remainder and count actual faces by parcel."""
    area, covered, left = row["area"], row["covered"], row["remaining"]
    difference = remainder(area, covered)
    if result["query"].get("export_uncovered") is not True:
        if left != difference:
            raise Issue("integrity")
        return False
    # A subtraction can leave a positive residual for a fully covered
    # parcel. The exporter counted only actual polygonal differences.
    rest = parcel.difference(zone) if covered else parcel
    multi = sh.MultiPolygon(polygon_parts(rest))
    check_remainder(area, covered, multi.area)
    if not multi.is_valid or left not in (difference, multi.area):
        raise Issue("integrity")
    return not multi.is_empty


def check_map_rows(result: Json, *, split: bool, side: str, radius: float) -> int:
    """Compare a legacy table with the projected map, including excluded parcels."""
    outlines, references = result["parcels"], result.get("water")
    if not isinstance(references, list) or not references:
        raise Issue("integrity")
    ledger = {row["id"]: row for row in result["rows"]}
    uncovered = 0
    try:
        zone = _surface(result.get("zone"), 1)
        if split and zone.area != result.get("zoneArea"):
            raise Issue("integrity")
        sites = [_read(item, index) for index, item in enumerate(references, 1)]
        tree = sh.STRtree(sites)
        shapes = [_surface(item.get("geometry"), n) for n, item in enumerate(outlines, 1)]
        west, _, east, _ = sh.total_bounds(shapes)
        center = (west + east) / 2
        for feature, parcel in zip(outlines, shapes, strict=True):
            row = ledger.get(feature["id"])
            selected = side == "all" or side == ("east" if parcel.centroid.x >= center else "west")
            distance = parcel.distance(sites[tree.nearest(parcel)])
            # A buffer lists this side even without positive coverage.
            # The proximity result includes tangencies at exactly the radius.
            if (row is not None) != (selected and (split or distance <= radius)):
                raise Issue("integrity")
            if row is not None:
                if distance != row["distance"] or parcel.area != row["area"]:
                    raise Issue("integrity")
                if split:
                    _check_coverage(feature, row, parcel, zone)
                    uncovered += _has_uncovered_export(result, row, parcel, zone)
        return uncovered
    except (
        Issue,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
        sh.errors.GEOSException,
    ) as exc:
        raise Issue("integrity") from exc


def nearest_segment(outline: object, references: object, distance: float) -> tuple[Json, int]:
    """Use the same projected snapshot and exact GEOS distance as the saved row."""
    if not isinstance(references, list) or not references:
        raise Issue("integrity")
    try:
        parcel = _read(outline, 1)
        if parcel.geom_type not in ("Polygon", "MultiPolygon"):
            raise Issue("integrity")
        sites = [_read(item, index) for index, item in enumerate(references, 1)]
        # The order of a spatial index is not stable. Input order is retained
        # in the reference layer, including when several sites touch a parcel.
        matches = sh.STRtree(sites).query_nearest(parcel, all_matches=True)
        if not len(matches):
            raise Issue("integrity")
        selected = int(min(matches))
        nearest = sites[selected]
        if parcel.distance(nearest) != distance:
            raise Issue("integrity")
        start, end = sh.shortest_line(parcel, nearest).coords
        segment = {"parcel": _endpoint(start), "reference": _endpoint(end), "ties": len(matches)}
        return segment, selected + 1
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, sh.errors.GEOSException) as exc:
        raise Issue("integrity") from exc
