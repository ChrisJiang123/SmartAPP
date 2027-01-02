"""Validate projected, clipped outlines before restoring an early change map."""

import math

import shapely as sh  # type: ignore[import-untyped]
from sa_spec.models import Issue, Json

from sa_data.parcels import read_geometry


def check_drawing(parcels: list[Json], extent: object) -> None:
    try:
        if (
            not isinstance(extent, list)
            or len(extent) != 4
            or any(type(value) not in (int, float) or not math.isfinite(value) for value in extent)
        ):
            raise Issue("integrity")
        west, south, east, north = extent
        if west >= east or south >= north:
            raise Issue("integrity")
        for number, item in enumerate(parcels, 1):
            # Use the import checks before constructing the surface. GEOS can
            # close an open ring or discard an empty part on its own.
            feature = {"type": "Feature", "geometry": item.get("geometry")}
            face = read_geometry(feature, "", number)
            if face.geom_type not in ("Polygon", "MultiPolygon"):
                raise Issue("integrity")
            left, bottom, right, top = face.bounds
            if not (west <= left < right <= east and south <= bottom < top <= north):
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
