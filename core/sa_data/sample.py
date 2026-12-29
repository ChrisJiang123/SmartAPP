"""Synthetic fields centred on the 114° meridian. No external basemap."""

import hashlib
import json
from math import cos, sin
from typing import Any

from sa_spec.models import File

# Archive B vector.SAMPLE_SITES, sorted by text ID and normalised before projection.
SITE_DIGEST = "483313009976c7b6a21644b4d4fae4e4fe71a2d17a07252b7781764fb53c8bd5"


def example_sites(keys: list[str], items: list[Any]) -> bool:
    if len(keys) != 2 or len(items) != 2 or any(p.geom_type != "Point" for p in items):
        return False
    positions = sorted((key, float(p.x), float(p.y)) for key, p in zip(keys, items, strict=True))
    raw = json.dumps(positions, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest() == SITE_DIGEST


# Normalised (identifier, envelope) pairs from the two rectangular archive fixtures.
PARCEL_DIGESTS = {
    20: "b12c4e2d841d606eebb3aeb522c60cfb63e4d7e8fb57aa7620ea9b838fc948db",
    5: "693637a2d888f60e418f87d76314187361d0931d0c6b3343c29706f3ade7a812",
}


def example_parcels(keys: list[str], items: list[Any]) -> bool:
    expected = PARCEL_DIGESTS.get(len(keys))
    if not expected or len(keys) != len(items):
        return False
    records = []
    for key, polygon in zip(keys, items, strict=True):
        if (
            polygon.geom_type != "Polygon"
            or len(polygon.interiors)
            or len(polygon.exterior.coords) != 5
            or not polygon.equals(polygon.envelope)
        ):
            return False
        records.append([key, *map(float, polygon.bounds)])
    raw = json.dumps(sorted(records), ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest() == expected


def example() -> list[File]:
    def file(name: str, features: list[dict[str, object]]) -> File:
        return File(
            name=name + ".geojson",
            content=json.dumps(
                {
                    "type": "FeatureCollection",
                    "crs": {"type": "name", "properties": {"name": "EPSG:4547"}},
                    "features": features,
                },
                separators=(",", ":"),
            ),
        )

    def feature(key: str, kind: str, coords: object) -> dict[str, object]:
        return {
            "type": "Feature",
            "id": key,
            "properties": {},
            "geometry": {"type": kind, "coordinates": coords},
        }

    def point(u: float, v: float) -> list[float]:
        return [
            round(500000 + u + v * 0.18 + 46 * sin(v / 290 + u / 540), 3),
            round(3320000 + v - u * 0.18 + 52 * sin(u / 260 + v / 620), 3),
        ]

    def stream(v: float) -> float:
        return 178 * sin(v / 255) + 62 * cos(v / 120) - 65

    channel = [point(stream(j), j) for j in range(-1450, 1451, 25)]
    parcels: list[dict[str, object]] = []
    for j in range(-7, 7):
        for i in range(-7, 7):
            west = i * 191 + 14
            south = j * 164 + 11
            mid = south + 75
            if abs(west + 85 - stream(mid)) < 198 or (i * 17 + j * 5) % 27 == 0:
                continue
            width = 155 + 12 * sin(i * 9 + j * 4)
            height = 132 + 9 * cos(i * 5 - j * 13)
            ring = [
                point(west, south),
                point(west + width, south),
                point(west + width, south + height),
                point(west, south + height),
            ]
            parcels.append(feature(f"D{len(parcels) + 1:03d}", "Polygon", [ring + ring[:1]]))
    return [file("地块", parcels), file("水源", [feature("W01", "LineString", channel)])]
