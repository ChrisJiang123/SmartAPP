"""Synthetic fields centred on the 114° meridian. No external basemap."""

import json
from math import cos, sin

from sa_spec.models import File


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
