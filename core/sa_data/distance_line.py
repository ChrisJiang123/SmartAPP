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


def check_map_distances(outlines: list[Json], references: object, rows: list[Json]) -> None:
    """Reproduce the original nearest-feature lookup once per unstamped table."""
    if not isinstance(references, list) or not references:
        raise Issue("integrity")
    ledger = {row["id"]: row for row in rows}
    try:
        sites = [_read(item, index) for index, item in enumerate(references, 1)]
        tree = sh.STRtree(sites)
        for number, feature in enumerate(outlines, 1):
            parcel = _read(feature.get("geometry"), number)
            if parcel.geom_type not in ("Polygon", "MultiPolygon"):
                raise Issue("integrity")
            row = ledger.get(feature["id"])
            if row is not None:
                nearest = sites[tree.nearest(parcel)]
                if parcel.distance(nearest) != row["distance"]:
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
