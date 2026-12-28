import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import shapely as sh  # type: ignore[import-untyped]
from pyproj import Transformer
from pyproj.exceptions import ProjError
from sa_crs.plane import check_extent, target, to_geo
from sa_spec import zh
from sa_spec.models import File, Issue, Json, Query, Reply
from shapely.geometry import mapping, shape  # type: ignore[import-untyped]


@dataclass
class Layer:
    name: str
    code: int
    assumed: bool
    keys: list[str]
    items: list[Any]


def check_coords(coords: Any, depth: int, polygon: bool) -> None:
    if not isinstance(coords, list) or not coords:
        raise Issue("geometry")
    if depth == 0:
        if len(coords) != 2 or not all(type(c) in (float, int) and math.isfinite(c) for c in coords):
            raise Issue("geometry")
        return
    # Reject nonclosed rings before GEOS would silently append a closing point.
    if polygon and depth == 1 and (len(coords) < 4 or coords[0] != coords[-1]):
        raise Issue("geometry")
    for child in coords:
        check_coords(child, depth - 1, polygon)


def parse(file: File) -> Layer:
    try:
        obj = json.loads(file.content.lstrip("\ufeff"))
        if obj["type"] != "FeatureCollection" or not isinstance(obj["features"], list):
            raise Issue("json")
        if not obj["features"]:
            raise Issue("empty")
        code = 4326
        if "crs" in obj:
            name = obj["crs"]["properties"]["name"]
            match = re.fullmatch(r"(?:urn:ogc:def:crs:)?EPSG::?(\d{4,5})", name, re.IGNORECASE)
            if not match:
                raise Issue("crs")
            code = int(match[1])
        to_geo(code)
        layer = Layer(file.name, code, "crs" not in obj, [], [])
        for i, row in enumerate(obj["features"], 1):
            geom = row["geometry"]
            if row.get("type") != "Feature" or not isinstance(geom, dict):
                raise Issue("geometry")
            kind = geom["type"]
            depth = {
                "Point": 0,
                "MultiPoint": 1,
                "LineString": 1,
                "MultiLineString": 2,
                "Polygon": 2,
                "MultiPolygon": 3,
            }.get(kind)
            if depth is None:
                raise Issue("geometry")
            check_coords(geom["coordinates"], depth, "Polygon" in kind)
            item = shape(geom)
            if item.is_empty or not item.is_valid:
                raise Issue("geometry")
            props = row.get("properties") or {}
            key = next(
                (
                    v
                    for v in (row.get("id"), props.get("id"), props.get("编号"), props.get("name"))
                    if v is not None
                ),
                i,
            )
            if type(key) not in (int, str) or not str(key).strip() or not str(key).isprintable():
                raise Issue("json")
            layer.keys.append(str(key))
            layer.items.append(item)
        return layer
    except Issue:
        raise
    except (
        TypeError,
        ValueError,
        KeyError,
        IndexError,
        AttributeError,
        OverflowError,
        RecursionError,
    ) as exc:
        raise Issue("json") from exc


def roles(layers: list[Layer]) -> tuple[Layer, Layer]:
    polygons = [i for i, v in enumerate(layers) if all("Polygon" in g.geom_type for g in v.items)]
    if len(polygons) == 2:
        water = [
            i for i, v in enumerate(layers) if re.search("水|河|water|river|lake", v.name, re.IGNORECASE)
        ]
        if len(water) == 1:
            polygons.remove(water[0])
    if len(polygons) != 1:
        raise Issue("roles")
    parcels, sites = layers[polygons[0]], layers[1 - polygons[0]]
    if len(set(parcels.keys)) != len(parcels.keys):
        raise Issue("duplicate")
    return parcels, sites


def project(layers: list[Layer]) -> int:
    first = layers[0].items[0].centroid
    plane = target([layer.code for layer in layers], first.x, first.y)
    for layer in layers:
        check_extent(layer.code, tuple(sh.total_bounds(layer.items)))
        if layer.code != plane:
            converter = Transformer.from_crs(layer.code, plane, always_xy=True)
            layer.items = [sh.transform(g, converter.transform, interleaved=False) for g in layer.items]
        check_extent(plane, tuple(sh.total_bounds(layer.items)))
        if not all(g.is_valid for g in layer.items):
            raise Issue("geometry")
    return plane


def convert(area_m2: float) -> float:
    # Use the original square metres, never a rounded intermediate display value.
    mu = area_m2 * 15 / 10000
    return float(f"{mu:.6g}") if abs(mu) < 0.1 else round(mu, 6)


def nearby(q: Query, files: list[File], step: Callable[[int], None]) -> Reply:
    if len(files) != 2:
        raise Issue("files")
    step(0)
    layers = [parse(f) for f in files]
    step(1)
    parcels, sites = roles(layers)
    try:
        plane = project(layers)
    except ProjError as exc:
        raise Issue("crs") from exc
    index = sh.STRtree(parcels.items)
    for i, g in enumerate(parcels.items):
        if any(j > i and g.relate_pattern(parcels.items[j], "T********") for j in index.query(g)):
            raise Issue("overlap")
    step(2)
    # Match the archived buffer preview. Select by distance to include exact tangencies.
    zone = sh.union_all([g.buffer(q.radius, quad_segs=64) for g in sites.items], grid_size=0.001)
    if zone.is_empty or not zone.is_valid:
        raise Issue("params")
    water_index = sh.STRtree(sites.items)
    west, _, east, _ = sh.total_bounds(parcels.items)
    center = (west + east) / 2
    rows: list[Json] = []
    objects = []
    for key, g in zip(parcels.keys, parcels.items, strict=True):
        side = "east" if g.centroid.x >= center else "west"
        distance = float(g.distance(sites.items[water_index.nearest(g)]))
        hit = q.side in ("all", side) and distance <= q.radius
        if hit:
            rows.append({"id": key, "area": g.area, "distance": distance})
        objects.append({"id": key, "hit": hit, "geometry": mapping(g)})
    rows.sort(key=lambda x: (x["distance"], x["id"]))
    area = math.fsum(row["area"] for row in rows)
    notices = [zh.PROJECTION.format(code=plane), zh.BUFFER]
    if any(v.assumed for v in layers):
        notices.insert(0, zh.ASSUMPTION)
    if q.side != "all":
        notices.append(zh.SIDE_NOTE)
    result = {
        "query": q.model_dump(),
        "count": len(rows),
        "area": area,
        "mu": convert(area),
        "rows": rows,
        "crs": plane,
        "parcels": objects,
        "water": [mapping(g) for g in sites.items],
        "zone": mapping(zone),
        "mode": "explore",
    }
    return Reply(outcome="changed", result=result, notices=notices)
