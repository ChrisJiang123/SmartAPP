"""Cross-check a projected map distance and return one pair of closest positions."""

from __future__ import annotations

import math
from typing import Any

import shapely as sh  # type: ignore[import-untyped]
from sa_spec.models import Issue, Json

from sa_data.parcels import read_geometry


def _read(geometry: object, number: int) -> Any:
    return read_geometry({"type": "Feature", "geometry": geometry}, "", number)


def _endpoint(coords: tuple[float, ...]) -> Json:
    east, north = coords
    if not math.isfinite(east) or not math.isfinite(north):
        raise Issue("integrity")
    return {"east": east, "north": north}


def check_map_rows(
    outlines: list[Json], references: object, rows: list[Json], *, split: bool, side: str, radius: float
) -> None:
    """Compare a legacy table with the projected map, including excluded parcels."""
    if not isinstance(references, list) or not references:
        raise Issue("integrity")
    ledger = {row["id"]: row for row in rows}
    try:
        sites = [_read(item, index) for index, item in enumerate(references, 1)]
        tree = sh.STRtree(sites)
        shapes = [_read(item.get("geometry"), n) for n, item in enumerate(outlines, 1)]
        west, _, east, _ = sh.total_bounds(shapes)
        center = (west + east) / 2
        for feature, parcel in zip(outlines, shapes, strict=True):
            if parcel.geom_type not in ("Polygon", "MultiPolygon"):
                raise Issue("integrity")
            row = ledger.get(feature["id"])
            selected = side == "all" or side == ("east" if parcel.centroid.x >= center else "west")
            distance = parcel.distance(sites[tree.nearest(parcel)])
            # A buffer lists this side even without positive coverage.
            # The proximity result includes tangencies at exactly the radius.
            if (row is not None) != (selected and (split or distance <= radius)):
                raise Issue("integrity")
            if row is not None and (distance != row["distance"] or parcel.area != row["area"]):
                raise Issue("integrity")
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
