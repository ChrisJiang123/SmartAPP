import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import shapely as sh  # type: ignore[import-untyped]
from pyproj import Transformer
from pyproj.exceptions import ProjError
from sa_crs.guide import common
from sa_crs.plane import check_extent, check_locations, expected_prefix, target, to_geo
from sa_spec import area as areas
from sa_spec import zh
from sa_spec.models import (
    BufferGuideQuery,
    BufferQuery,
    CoordinateIssue,
    DetailedIssue,
    File,
    Issue,
    Json,
    Query,
    Reply,
)
from shapely.geometry import mapping, shape  # type: ignore[import-untyped]

from sa_data.formats import (
    IdentifierTypeError,
    InvalidIdentifier,
    InvalidProperties,
    check_id,
    read_geojson,
)
from sa_data.geopackage import read_parcels
from sa_data.parcel_geometry import overlap, polygon
from sa_data.uncovered import layer as uncovered_layer


@dataclass
class Layer:
    name: str
    code: int
    assumed: bool
    keys: list[str]
    items: list[Any]
    attributes: list[Json | None] = field(default_factory=list)
    trimmed: int = 0
    package_notes: list[str] = field(default_factory=list)
    generated: list[int] = field(default_factory=list)
    extent_warning: str = ""

    def notes(self) -> list[str]:
        notes = self.package_notes.copy()
        if self.extent_warning:
            notes.append(self.extent_warning)
        if self.trimmed:
            notes.append(zh.ID_STRIPPED.format(name=self.name, count=self.trimmed))
        if self.generated:
            notes.append(zh.ID_GENERATED.format(name=self.name, count=len(self.generated)))
        return notes

    def conflict(self) -> str | None:
        positions: dict[str, int] = {}
        for index, value in enumerate(self.keys, 1):
            first = positions.setdefault(value, index)
            if first == index:
                continue
            detail = zh.ID_CONFLICT.format(name=self.name, first=first, second=index)
            for position in (first, index):
                if position in self.generated:
                    detail += zh.ID_POSITION.format(position=position)
            return detail
        return None


def check_coords(coords: Any, depth: int) -> None:
    if not isinstance(coords, list) or not coords:
        raise Issue("geometry")
    if depth == 0:
        if len(coords) != 2 or not all(type(c) in (float, int) and math.isfinite(c) for c in coords):
            raise Issue("geometry")
        return
    for child in coords:
        check_coords(child, depth - 1)


def read_geometry(row: object, name: str, position: int) -> Any:
    try:
        if not isinstance(row, dict) or row.get("type") != "Feature":
            raise Issue("geometry")
        geom = row.get("geometry")
        if not isinstance(geom, dict):
            raise Issue("geometry")
        kind = geom.get("type")
        if not isinstance(kind, str):
            raise Issue("geometry")
        if kind in ("Polygon", "MultiPolygon"):
            return polygon(geom, name, position)
        depth = {"Point": 0, "MultiPoint": 1, "LineString": 1, "MultiLineString": 2}.get(kind)
        if depth is None:
            raise Issue("geometry")
        check_coords(geom.get("coordinates"), depth)
        item = shape(geom)
        if item.is_empty or not item.is_valid:
            raise Issue("geometry")
        return item
    except DetailedIssue:
        raise
    except (ValueError, TypeError, OverflowError, sh.errors.GEOSException):
        raise DetailedIssue(
            "geometry",
            zh.FEATURE_ERROR.format(name=name, position=position, reason=zh.ERRORS["geometry"]),
        ) from None


def parse(file: File, *, parcel: bool | None = None) -> Layer:
    if file.name.lower().endswith(".gpkg"):
        code, keys, polygons, notes, warning = read_parcels(file)
        return Layer(file.name, code, False, keys, polygons, package_notes=notes, extent_warning=warning)
    try:
        obj = read_geojson(file.content, parcel=parcel, name=file.name)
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
            item = read_geometry(row, file.name, i)
            layer.attributes.append(row.get("properties"))
            props = row.get("properties") or {}
            # An explicit null identifier is invalid even when another label exists.
            for container, label in ((row, "id"), (props, "id"), (props, "编号"), (props, "name")):
                if label in container:
                    key = container[label]
                    break
            else:
                layer.generated.append(i)
                key = i
            try:
                identifier = check_id(key)
            except (IdentifierTypeError, InvalidIdentifier) as exc:
                raise DetailedIssue(
                    "feature_id",
                    zh.FEATURE_ERROR.format(name=file.name, position=i, reason=zh.ERRORS["feature_id"]),
                ) from exc
            layer.trimmed += identifier != str(key)
            layer.keys.append(identifier)
            layer.items.append(item)
        return layer
    except InvalidProperties as exc:
        raise DetailedIssue(
            "properties",
            zh.FEATURE_ERROR.format(
                name=file.name, position=exc.position, reason=zh.ERRORS["properties"]
            ),
        ) from exc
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
    if conflict := parcels.conflict():
        raise DetailedIssue("duplicate", conflict)
    return parcels, sites


def check_source(layer: Layer) -> None:
    zone = expected_prefix(layer.code)
    if zone is not None:
        bounds = sh.total_bounds(layer.items)
        if any(e // 1_000_000 != zone for e in bounds[::2]):
            template = zh.LAYER_ZONE if zone else zh.LAYER_NO_ZONE
            raise CoordinateIssue("prefix", template.format(name=layer.name, code=layer.code, zone=zone))
    check_layer(layer.code, layer.items)


def check_layer(code: int, items: list[Any]) -> None:
    if all(item.geom_type in ("Point", "MultiPoint") for item in items):
        coordinates = sh.get_coordinates(items)
        check_locations(code, coordinates[:, 0].tolist(), coordinates[:, 1].tolist())
    else:
        check_extent(code, tuple(sh.total_bounds(items)))


def project(layers: list[Layer], requested: int | None = None) -> int:
    for layer in layers:
        check_source(layer)
    return _project_checked(layers, requested)


def _project_checked(layers: list[Layer], requested: int | None) -> int:
    first = layers[0].items[0].centroid
    if requested is None:
        plane = target([layer.code for layer in layers], first.x, first.y)
    else:
        if to_geo(requested) == requested:
            raise Issue("metric_required")
        if any(to_geo(layer.code) != to_geo(requested) for layer in layers):
            raise Issue("datum")
        plane = requested
    for layer in layers:
        if layer.code != plane:
            converter = Transformer.from_crs(layer.code, plane, always_xy=True, allow_ballpark=False)
            layer.items = [sh.transform(g, converter.transform, interleaved=False) for g in layer.items]
            check_layer(plane, layer.items)
        if not all(g.is_valid for g in layer.items):
            raise Issue("geometry")
    return plane


def convert(area_m2: float) -> float:
    return areas.convert(area_m2, "亩")


def source_layers(layers: list[Layer], source: int) -> None:
    to_geo(source)
    for layer in layers:
        if not layer.assumed and layer.code != source:
            raise Issue("source_conflict")
        layer.code = source
        layer.assumed = False


def projection_guide(sites: Layer, parcels: Layer, radius: float) -> Json:
    return common(
        sites.code,
        sh.total_bounds(sites.items).tolist(),
        sh.total_bounds(parcels.items).tolist(),
        radius,
    )


def buffer_projection(q: BufferGuideQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    if len(files) != 2:
        raise Issue("files")
    step(0)
    layers = [parse(f) for f in files]
    parcels, sites = roles(layers)
    source_layers(layers, q.source)
    for layer in layers:
        check_source(layer)
    step(1)
    if conflict := overlap(parcels.items, parcels.name):
        raise DetailedIssue("overlap", conflict)
    result = projection_guide(sites, parcels, q.radius)
    return Reply(outcome="unchanged", result=result, notices=[result["reason"]])


def nearby(q: Query, files: list[File], step: Callable[[int], None]) -> Reply:
    return _measure(q, files, step, False)


def buffer(q: BufferQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    return _measure(q, files, step, True)


def _remainder(total: float, covered: float) -> float:
    # Numeric consistency only. Source: archive/wip, buffer_geometry.remainder.
    if not (0 < total < math.inf and 0 <= covered <= total + max(1e-5, total * 1e-8)):
        raise Issue("balance")
    return max(0.0, total - covered)


def _measure(q: Query, files: list[File], step: Callable[[int], None], split: bool) -> Reply:
    if len(files) != 2:
        raise Issue("files")
    step(0)
    layers = [parse(f) for f in files]
    parcels, sites = roles(layers)
    specified = q if isinstance(q, BufferQuery) else None
    if specified and specified.sites_format == "csv" and not sites.name.lower().endswith(".csv"):
        raise Issue("sites_format")
    if specified and specified.source is not None:
        source_layers(layers, specified.source)
        if specified.epsg in (4326, 4490):
            raise Issue("metric_required")
        if specified.shared_crs and specified.epsg != specified.source:
            raise Issue("target_conflict")
    if (
        specified
        and specified.site_label
        and specified.site_label not in sites.name
        and re.search("水源|学校|车站|水井|站点|村道|河流|水渠|商店|公园|小区", sites.name)
    ):
        raise Issue("site_conflict")
    try:
        for layer in layers:
            check_source(layer)
    except ProjError as exc:
        raise Issue("crs") from exc
    step(1)
    guide = None
    if specified and specified.source in (4326, 4490):
        guide = projection_guide(sites, parcels, q.radius)
    try:
        plane = _project_checked(layers, specified.epsg if specified else None)
    except ProjError as exc:
        raise Issue("crs") from exc
    if conflict := overlap(parcels.items, parcels.name):
        raise DetailedIssue("overlap", conflict)
    step(2)
    # Match the archived buffer preview. Select by distance to include exact tangencies.
    zone = sh.union_all(
        [g.buffer(q.radius, quad_segs=64) for g in sites.items], grid_size=None if split else 0.001
    )
    if zone.is_empty or not zone.is_valid:
        raise Issue("params")
    water_index = sh.STRtree(sites.items)
    west, _, east, _ = sh.total_bounds(parcels.items)
    center = (west + east) / 2
    rows: list[Json] = []
    objects: list[Json] = []
    uncovered: list[tuple[str, Any]] = []
    coverage: list[tuple[str, Any]] = []
    for key, g in zip(parcels.keys, parcels.items, strict=True):
        side = "east" if g.centroid.x >= center else "west"
        distance = float(g.distance(sites.items[water_index.nearest(g)]))
        hit = q.side in ("all", side) and distance <= q.radius
        record: Json = {"id": key, "area": g.area, "distance": distance}
        obj: Json = {"id": key, "geometry": mapping(g)}
        if split and q.side in ("all", side):
            cut = g.intersection(zone)
            covered = float(cut.area)
            record.update(covered=covered, remaining=_remainder(g.area, covered))
            if specified and specified.export_uncovered:
                parts = [
                    p
                    for p in sh.get_parts(g.difference(zone) if covered else g)
                    if p.geom_type == "Polygon" and p.area > 0
                ]
                multi = sh.MultiPolygon(parts)
                if not math.isclose(multi.area, record["remaining"], rel_tol=1e-8, abs_tol=1e-5):
                    raise Issue("balance")
                # Archived buffer_geometry uses the actual difference area for an exported
                # layer. A subtraction residual must not imply a non-existent polygon.
                record["remaining"] = float(multi.area)
                if not multi.is_empty:
                    uncovered.append((key, multi))
            hit = covered > 0
            if hit:
                # Exclude isolated tangencies from a mixed intersection.
                parts = [p for p in sh.get_parts(cut) if p.area > 0]
                positive = sh.union_all(parts)
                obj["coverage"] = mapping(positive)
                if specified and specified.export_coverage:
                    shape = sh.MultiPolygon([positive]) if positive.geom_type == "Polygon" else positive
                    if not math.isclose(shape.area, covered, rel_tol=1e-8, abs_tol=1e-5):
                        raise Issue("balance")
                    coverage.append((key, shape))
            rows.append(record)
        elif hit:
            rows.append(record)
        obj["hit"] = hit
        objects.append(obj)
    rows.sort(key=lambda x: (x["distance"], x["id"]))
    area = math.fsum(row["area"] for row in rows)
    notices = [zh.PROJECTION.format(code=plane), zh.BUFFER_NOTE if split else zh.BUFFER]
    if specified and specified.source is not None:
        notices.insert(
            0, zh.GRID_DECLARATION.format(source=specified.source, epsg=plane, name=sites.name)
        )
        if specified.shared_crs:
            notices.append(zh.GRID_SHARED)
        if plane == 3857:
            notices.append(zh.GRID_WEB)
    if any(v.assumed for v in layers):
        notices.insert(0, zh.ASSUMPTION)
    for layer in layers:
        notices.extend(layer.notes())
    if q.side != "all":
        notices.append(zh.SIDE_NOTE)
    result: Json = {
        "analysis": "buffer" if split else "near",
        "query": q.model_dump(exclude_none=True),
        "count": sum(1 for obj in objects if obj["hit"]),
        "area": area,
        "mu": convert(area),
        "rows": rows,
        "crs": plane,
        "parcels": objects,
        "water": [mapping(g) for g in sites.items],
        "zone": mapping(zone),
        "mode": "explore",
    }
    if specified and specified.source is not None:
        result["sourceCrs"] = specified.source
        if guide:
            result["projectionGuide"] = guide
            notices.append(zh.GUIDE_USED.format(epsg=plane, reason=guide["reason"]))
    if split:
        covered = math.fsum(r["covered"] for r in rows)
        remaining = math.fsum(r["remaining"] for r in rows)
        if not math.isclose(covered + remaining, area, rel_tol=1e-8, abs_tol=1e-5):
            raise Issue("balance")
        if specified and specified.export_uncovered:
            result.update(geopackage=uncovered_layer(plane, uncovered), uncoveredCount=len(uncovered))
            notices.append(
                zh.UNCOVERED.format(count=len(uncovered)) if uncovered else zh.UNCOVERED_EMPTY
            )
            notices.append(zh.GPKG_NOTE)
        if specified and specified.export_coverage:
            result.update(
                geopackage=uncovered_layer(plane, coverage, coverage=True), coverageCount=len(coverage)
            )
            notices.append(
                zh.COVERAGE_EXPORT.format(count=len(coverage)) if coverage else zh.COVERAGE_EMPTY
            )
            notices.append(zh.GPKG_NOTE)
        if specified and specified.area_unit:
            factor = areas.factor(specified.area_unit)
            result.update(
                displayArea=covered * factor, displayUnit=specified.area_unit, displayFactor=factor
            )
            if specified.area_unit != "平方米":
                notices.append(zh.AREA_DISPLAY_NOTE.format(unit=specified.area_unit))
        result.update(
            covered=covered,
            remaining=remaining,
            zoneArea=zone.area,
            outside=_remainder(zone.area, covered),
            mu=convert(covered),
        )
        if q.side == "all":
            result["areaSummary"] = areas.summary(
                area,
                zone.area,
                covered,
                remaining,
                result["outside"],
                specified.area_unit if specified else None,
            )
    return Reply(outcome="changed", result=result, notices=notices)
