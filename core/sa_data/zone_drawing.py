"""Validate projected, clipped outlines before restoring an early change map."""

import math

import shapely as sh  # type: ignore[import-untyped]
from sa_spec.models import File, Issue, Json

from sa_data.parcels import read_geometry
from sa_data.zonal import ZoneLayer, drawn_face


def check_drawing(result: Json, files: list[File]) -> None:
    from sa_data.change import split_zonal

    try:
        extent = result.get("extent")
        zones = result["zonal"]
        parcels = zones["parcels"]
        if (
            not isinstance(extent, list)
            or len(extent) != 4
            or any(type(value) not in (int, float) or not math.isfinite(value) for value in extent)
        ):
            raise Issue("integrity")
        west, south, east, north = extent
        if west >= east or south >= north:
            raise Issue("integrity")
        source, code = result.get("sourceCrs"), result.get("crs")
        query = result["query"]
        if type(source) is not int or type(code) is not int or not isinstance(query, dict):
            raise Issue("integrity")
        if query.get("source") is not None and (
            type(query["source"]) is not int or query["source"] != source
        ):
            raise Issue("integrity")
        _, _, parcel_file, _ = split_zonal(files, [])
        layer = ZoneLayer(parcel_file, query.get("source"), code)
        if layer.source != source or layer.keys != [row["id"] for row in zones["rows"]]:
            raise Issue("integrity")
        frame = sh.box(west, south, east, north)
        originals = dict(zip(layer.keys, layer.shapes, strict=True))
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
            original = originals.pop(item["id"])
            clipped = original if frame.covers(original) else frame.intersection(original)
            if not face.equals(drawn_face(clipped)):
                raise Issue("integrity")
        # An outside parcel has a ledger row but no positive area on the map.
        if any(frame.intersection(poly).area > 0 for poly in originals.values()):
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
