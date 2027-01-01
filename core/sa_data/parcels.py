import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import PureWindowsPath
from typing import Any

import shapely as sh  # type: ignore[import-untyped]
from pyproj import Transformer
from pyproj.exceptions import ProjError
from sa_crs.guide import common, comparison, parameters
from sa_crs.plane import (
    VECTOR_MERCATOR,
    MercatorEasting,
    OutsideArea,
    check_extent,
    check_locations,
    expected_prefix,
    target,
    vector_base,
)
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
from sa_spec.phrases import SITE
from shapely.geometry import mapping, shape  # type: ignore[import-untyped]

from sa_data import parcel_ids, sample
from sa_data.buffer_geometry import buffer_zone, partition
from sa_data.formats import (
    IdentifierTypeError,
    InvalidIdentifier,
    InvalidProperties,
    check_id,
    read_geojson,
)
from sa_data.geopackage import PackageSource, read_parcels
from sa_data.parcel_geometry import overlap, polygon, vertex_issue
from sa_data.shp import normalize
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
    identifier_sources: dict[str, int] = field(default_factory=dict)
    parcel_example: bool = False
    site_example: bool = False
    key_origins: list[tuple[str, bool]] = field(default_factory=list)
    package_source: PackageSource | None = None

    def notes(self) -> list[str]:
        notes = self.package_notes.copy()
        if self.site_example:
            notes.append(zh.SITE_EXAMPLE)
        if self.parcel_example:
            notes.append(zh.PARCEL_EXAMPLE)
        if self.extent_warning:
            notes.append(self.extent_warning)
        if self.trimmed:
            notes.append(zh.ID_STRIPPED.format(name=self.name, count=self.trimmed))
        if self.generated:
            notes.append(zh.ID_GENERATED.format(name=self.name, count=len(self.generated)))
        for path in ("properties.编号", "properties.name"):
            if count := self.identifier_sources.get(path):
                notes.append(zh.ID_SOURCE.format(name=self.name, field=path, count=count))
        return notes

    def conflict(self, report: Json | None = None) -> str | None:
        match = parcel_ids.conflict(self.keys, self.generated)
        if not match:
            return None
        if report is not None:
            report["identifierConflict"] = match
        return parcel_ids.describe(self.name, match)


def check_coords(coords: object, depth: int, name: str, position: int, part: int = 0) -> None:
    if depth == 2:
        if not isinstance(coords, list) or not coords:
            raise Issue("geometry")
        for number, line in enumerate(coords, 1):
            check_coords(line, 1, name, position, number)
        return
    points = [coords] if depth == 0 else coords
    if not isinstance(points, list) or not points:
        raise Issue("geometry")
    for index, point in enumerate(points, 1):
        if reason := vertex_issue(point):
            prefix = zh.FACE_PART.format(part=part) if part else ""
            vertex = zh.GEOMETRY_POINT if depth == 0 else zh.GEOMETRY_POSITION.format(vertex=index)
            raise DetailedIssue(
                "geometry",
                zh.FEATURE_ERROR.format(name=name, position=position, reason=prefix + vertex + reason),
            )


def read_geometry(row: object, name: str, position: int) -> Any:
    def problem(reason: str) -> DetailedIssue:
        return DetailedIssue(
            "geometry", zh.FEATURE_ERROR.format(name=name, position=position, reason=reason)
        )

    try:
        if not isinstance(row, dict) or row.get("type") != "Feature":
            raise Issue("geometry")
        if "geometry" not in row:
            raise problem(zh.GEOMETRY_MISSING)
        geom = row["geometry"]
        if geom is None:
            raise problem(zh.GEOMETRY_NULL)
        if not isinstance(geom, dict):
            raise problem(zh.GEOMETRY_OBJECT)
        kind = geom.get("type")
        if not isinstance(kind, str) or not kind.strip():
            raise problem(zh.GEOMETRY_KIND)
        if kind in ("Polygon", "MultiPolygon"):
            return polygon(geom, name, position)
        depth = {"Point": 0, "MultiPoint": 1, "LineString": 1, "MultiLineString": 2}.get(kind)
        if depth is None:
            raise problem(zh.GEOMETRY_UNSUPPORTED)
        coords = geom.get("coordinates")
        if coords is None or coords == []:
            raise problem(zh.GEOMETRY_COORDS)
        check_coords(coords, depth, name, position)
        item = shape(geom)
        if item.is_empty or not item.is_valid:
            raise Issue("geometry")
        return item
    except DetailedIssue:
        raise
    except (ValueError, TypeError, OverflowError, sh.errors.GEOSException):
        raise problem(zh.ERRORS["geometry"]) from None


def parse(file: File, *, parcel: bool | None = None) -> Layer:
    if file.name.lower().endswith(".gpkg"):
        code, keys, polygons, notes, warning, origin = read_parcels(file)
        return Layer(
            file.name,
            code,
            False,
            keys,
            polygons,
            package_notes=notes,
            extent_warning=warning,
            package_source=origin,
        )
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
        vector_base(code)
        layer = Layer(file.name, code, "crs" not in obj, [], [])
        for i, row in enumerate(obj["features"], 1):
            item = read_geometry(row, file.name, i)
            layer.attributes.append(row.get("properties"))
            key, path = parcel_ids.source(row, i)
            try:
                identifier = check_id(key)
            except (IdentifierTypeError, InvalidIdentifier) as exc:
                raise DetailedIssue(
                    "feature_id",
                    zh.FEATURE_ERROR.format(name=file.name, position=i, reason=zh.ERRORS["feature_id"]),
                ) from exc
            layer.identifier_sources[path] = layer.identifier_sources.get(path, 0) + 1
            if path == "position":
                layer.generated.append(i)
            layer.trimmed += identifier != str(key)
            layer.keys.append(identifier)
            layer.key_origins.append((path, identifier != str(key)))
            layer.items.append(item)
        layer.parcel_example = sample.example_parcels(layer.keys, layer.items)
        layer.site_example = sample.example_sites(layer.keys, layer.items)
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


def _leaf(name: str) -> str:
    # A folder (including a Windows path on a different host) cannot
    # identify a reference. Never add it to the displayed filename.
    leaf = PureWindowsPath(name).name
    if not leaf or not leaf.isprintable():
        raise Issue("files")
    return leaf


def _parcel_name(layer: Layer) -> bool:
    return bool(re.search(r"地块|宗地|parcel", _leaf(layer.name), re.IGNORECASE))


def roles(layers: list[Layer], *, named: bool = False) -> tuple[Layer, Layer]:
    polygons = [i for i, v in enumerate(layers) if all("Polygon" in g.geom_type for g in v.items)]
    if len(polygons) == 2:
        water = [
            i
            for i, v in enumerate(layers)
            if re.search("水|河|water|river|lake", _leaf(v.name), re.IGNORECASE)
        ]
        if len(water) == 1:
            # “河东地块” may identify the parcels' location, not a river.
            # Never swap an old pair of polygon inputs based on a new guess.
            if _parcel_name(layers[water[0]]):
                raise Issue("roles")
            polygons.remove(water[0])
        elif not water and named:
            # Resolve only a previously unassigned pair. A user-selected
            # category must still match the actual reference below.
            marked = [i for i in polygons if _parcel_name(layers[i])]
            if len(marked) == 1:
                ref = 1 - marked[0]
                if len(set(re.findall(SITE, _leaf(layers[ref].name)))) == 1:
                    polygons.remove(ref)
    if len(polygons) != 1:
        raise Issue("roles")
    parcels, sites = layers[polygons[0]], layers[1 - polygons[0]]
    if conflict := parcels.conflict():
        raise DetailedIssue("duplicate", conflict)
    return parcels, sites


def _layer_file(layers: list[Layer], layer: Layer) -> Json:
    return {"position": 1 if layer is layers[0] else 2, "name": _leaf(layer.name)}


def _saved_layer(file: File, data: Json) -> Layer:
    if file.name.lower().endswith(".csv"):
        from sa_data.csv_points import convert

        # The project stores the original bytes, selected columns and codec.
        # Use this version's declaration just as the buffer command did.
        source = data.get("query", {}).get("source") if data.get("analysis") == "buffer" else None
        if source is not None and file.source_epsg is None:
            file = file.model_copy(update={"source_epsg": source})
        file, _ = convert(file, allow_site=True)
    return parse(file)


def _attachment(files: list[File], name: str, record: Json) -> Json:
    if len(files) == 2:
        return record
    slots = [i for i, file in enumerate(files, 1) if file.name == name]
    if len(slots) != 1 or _leaf(name) != record["name"]:
        raise Issue("integrity")
    return {**record, "layerPosition": record["position"], "position": slots[0]}


def record_attachments(files: list[File], inputs: list[File], result: Json) -> None:
    """Resolve positions before discarding the correspondence between layers and sidecars."""
    for key in ("parcelFile", "referenceFile"):
        if key in result:
            record = result[key]
            name = inputs[record["position"] - 1].name
            result[key] = _attachment(files, name, record)


def _checked_layers(files: list[File], data: Json) -> tuple[Json, Layer, Json]:
    """Verify the role from the original layers, including older saved results."""
    inputs, _ = normalize(files)
    if len(inputs) != 2:
        raise Issue("integrity")
    layers = [_saved_layer(file, data) for file in inputs]
    parcels, sites = roles(layers, named=bool(data.get("query", {}).get("site_label")))

    def check(layer: Layer, key: str) -> Json:
        slot = _layer_file(layers, layer)
        original = _attachment(files, layer.name, slot)
        if key in data:
            record = data[key]
            if not isinstance(record, dict) or type(record.get("position")) is not int:
                raise Issue("integrity")
            # Older maps recorded the two normalized layers, not the file slots.
            if "layerPosition" in record:
                if record != original or type(record["layerPosition"]) is not int:
                    raise Issue("integrity")
            elif record != slot:
                raise Issue("integrity")
        return original

    return check(parcels, "parcelFile"), parcels, check(sites, "referenceFile")


def checked_reference(files: list[File], data: Json) -> tuple[Json, set[str]]:
    _, _, source = _checked_layers(files, data)
    return source, set(re.findall(SITE, source["name"]))


def checked_identifier(files: list[File], data: Json, key: str) -> Json:
    """Map order follows source features. Distance-sorted hits may omit a parcel entirely."""
    location, parcels, _ = _checked_layers(files, data)
    shapes = data.get("parcels")
    if not isinstance(shapes, list) or len(shapes) != len(parcels.keys):
        raise Issue("integrity")
    for obj, label in zip(shapes, parcels.keys, strict=True):
        if not isinstance(obj, dict) or obj.get("id") != label:
            raise Issue("integrity")
    return _identifier(files, location, parcels, key)


def checked_zone_identifier(files: list[File], data: Json, key: str) -> Json:
    """The complete zone ledger is ordered by ID. The clipped map omits outside parcels."""
    from sa_data.change import split_zonal

    _, _, file, _ = split_zonal(files, [])
    parcels = parse(file, parcel=True)
    source = data.get("sourceCrs")
    if (
        type(source) is not int
        or (not parcels.assumed and source != parcels.code)
        or parcels.generated
        or parcels.conflict()
    ):
        raise Issue("integrity")
    rows = data["zonal"].get("rows")
    if not isinstance(rows, list) or len(rows) != len(parcels.keys):
        raise Issue("integrity")
    for row, label in zip(rows, sorted(parcels.keys), strict=True):
        if not isinstance(row, dict) or row.get("id") != label:
            raise Issue("integrity")
    slots = [i for i, item in enumerate(files, 1) if item.name == file.name]
    if len(slots) != 1:
        raise Issue("integrity")
    location = {"name": _leaf(file.name), "position": slots[0]}
    return _identifier(files, location, parcels, key)


def _identifier(files: list[File], location: Json, parcels: Layer, key: str) -> Json:
    if key not in parcels.keys:
        raise Issue("integrity")
    index = parcels.keys.index(key)
    if source := parcels.package_source:
        # The column may literally be named "position". A selected column
        # always comes from the file, even when its values match row numbers.
        return {
            **location,
            "feature": index + 1,
            "orderBy": source.order_by,
            "layer": source.layer,
            "field": source.field,
            "trimmed": index + 1 in source.trimmed_rows,
            "generated": False,
        }
    if len(parcels.key_origins) != len(parcels.keys):
        raise Issue("integrity")
    path, trimmed = parcels.key_origins[index]
    if parcels.name.lower().endswith(".shp") and path != "position":
        stem = PureWindowsPath(parcels.name).stem.casefold()
        tables = [
            {"position": i, "name": _leaf(file.name)}
            for i, file in enumerate(files, 1)
            if file.name.lower().endswith(".dbf") and PureWindowsPath(file.name).stem.casefold() == stem
        ]
        if len(tables) != 1 or not path.startswith("properties."):
            raise Issue("integrity")
        location["attributes"] = tables[0]
        path = path.removeprefix("properties.")
    return {
        **location,
        "feature": index + 1,
        "field": path,
        "trimmed": trimmed,
        "generated": path == "position",
    }


def check_source(layer: Layer, *, calculation: int | None = None) -> None:
    zone = expected_prefix(layer.code)
    if zone is not None:
        bounds = sh.total_bounds(layer.items)
        if any(e // 1_000_000 != zone for e in bounds[::2]):
            template = zh.LAYER_ZONE if zone else zh.LAYER_NO_ZONE
            raise CoordinateIssue("prefix", template.format(name=layer.name, code=layer.code, zone=zone))
    try:
        check_layer(layer.code, layer.items)
    except OutsideArea as exc:
        if isinstance(exc, MercatorEasting):
            message = zh.MERCATOR_EASTING
        elif layer.code in VECTOR_MERCATOR:
            message = zh.MERCATOR_SOURCE
        else:
            message = zh.LAYER_AREA
        raise DetailedIssue("crs", message.format(name=layer.name, code=layer.code)) from exc
    except Issue as exc:
        if str(exc) != "web_extent":
            raise
        template = zh.WEB_CALCULATION_AREA if calculation == layer.code else zh.WEB_SOURCE_AREA
        raise DetailedIssue("web_extent", template.format(name=layer.name, code=layer.code)) from exc


def check_layer(code: int, items: list[Any]) -> None:
    if code in VECTOR_MERCATOR or all(item.geom_type in ("Point", "MultiPoint") for item in items):
        coordinates = sh.get_coordinates(items)
        check_locations(code, coordinates[:, 0].tolist(), coordinates[:, 1].tolist(), vector=True)
    else:
        check_extent(code, tuple(sh.total_bounds(items)))


def check_vector_layer(layer: Layer, calculation: int | None) -> Json:
    """Return projected bounds separately. Leave the source geometries in their own CRS."""
    check_source(layer, calculation=calculation)
    if calculation is None:
        return {}
    projected = replace(layer)
    _project_checked([projected], calculation)
    return {
        "calculationCrs": calculation,
        "calculationBounds": [float(n) for n in sh.total_bounds(projected.items)],
    }


def project(layers: list[Layer], requested: int | None = None) -> int:
    for layer in layers:
        check_source(layer)
    return _project_checked(layers, requested)


class _PacificEdge(DetailedIssue):
    """Projection cut crossed by one connected component."""


def review_pacific_edges(files: list[File], source: int, plane: int) -> bool:
    """Check the original linework, before projecting or dissolving any buffers."""
    inputs, _ = normalize(files)
    if len(inputs) != 2:
        raise Issue("integrity")
    data = {"analysis": "buffer", "query": {"source": source}}
    layers = [_saved_layer(file, data) for file in inputs]
    source_layers(layers, source)
    try:
        project(layers, plane)
    except _PacificEdge:
        return True
    except ProjError as exc:
        raise Issue("crs") from exc
    return False


def pacific_pair(source: int, plane: int) -> bool:
    return (source == 3832 and plane in (3395, 3857)) or (plane == 3832 and source in (4326, 3395, 3857))


def saved_pacific_pair(data: Json) -> tuple[int, int] | None:
    if data.get("analysis") != "buffer":
        return None
    source, plane = data["query"].get("source"), data["crs"]
    if type(source) is int and type(plane) is int and pacific_pair(source, plane):
        return source, plane
    return None


def _check_pacific_edges(layer: Layer, plane: int, projected: list[Any]) -> None:
    # After both CRS extent checks, the Pacific area has two disjoint
    # longitude intervals on either side of 180 degrees. In Greenwich-based
    # Mercator grids and longitude coordinates they have opposite signs.
    # A single part spanning both intervals cannot retain its edges when
    # we change the cut. Never compare unrelated points, islands or lines.
    if not pacific_pair(layer.code, plane):
        return
    parts = projected if layer.code == 3832 else layer.items
    bounds = sh.bounds(sh.get_parts(parts))
    if ((bounds[:, 0] < 0) & (bounds[:, 2] > 0)).any():
        raise _PacificEdge(
            "crs", zh.PACIFIC_EDGES.format(name=layer.name, code=layer.code, target=plane)
        )


def _project_checked(layers: list[Layer], requested: int | None) -> int:
    first = layers[0].items[0].centroid
    if requested is None:
        plane = target([layer.code for layer in layers], first.x, first.y)
    else:
        if vector_base(requested) == requested:
            raise Issue("metric_required")
        if any(vector_base(layer.code) != vector_base(requested) for layer in layers):
            raise Issue("datum")
        plane = requested
    for layer in layers:
        if layer.code != plane:
            converter = Transformer.from_crs(layer.code, plane, always_xy=True, allow_ballpark=False)
            projected = [sh.transform(g, converter.transform, interleaved=False) for g in layer.items]
            try:
                check_layer(plane, projected)
            except OutsideArea as exc:
                template = zh.MERCATOR_TARGET if plane in VECTOR_MERCATOR else zh.LAYER_TARGET_AREA
                message = template.format(name=layer.name, code=layer.code, target=plane)
                raise DetailedIssue("crs", message) from exc
            _check_pacific_edges(layer, plane, projected)
            layer.items = projected
        if not all(g.is_valid for g in layer.items):
            raise Issue("geometry")
    return plane


def convert(area_m2: float) -> float:
    return areas.convert(area_m2, "亩")


def source_layers(layers: list[Layer], source: int) -> None:
    vector_base(source)
    for layer in layers:
        if not layer.assumed and layer.code != source:
            raise DetailedIssue(
                "source_conflict",
                zh.LAYER_SOURCE_CONFLICT.format(name=layer.name, actual=layer.code, source=source),
            )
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
    parcels, sites = roles(layers, named=True)
    source_layers(layers, q.source)
    for layer in layers:
        check_source(layer)
    step(1)
    if conflict := overlap(parcels.items, parcels.name):
        raise DetailedIssue("overlap", conflict)
    result = projection_guide(sites, parcels, q.radius)
    notices = [result["reason"]]
    if all("Polygon" in item.geom_type for item in sites.items):
        notices.append(zh.POLYGON_ROLES.format(parcels=_leaf(parcels.name), reference=_leaf(sites.name)))
    return Reply(outcome="unchanged", result=result, notices=notices)


def nearby(q: Query, files: list[File], step: Callable[[int], None]) -> Reply:
    return _measure(q, files, step, False)


def buffer(q: BufferQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    return _measure(q, files, step, True)


def _measure(q: Query, files: list[File], step: Callable[[int], None], split: bool) -> Reply:
    if len(files) != 2:
        raise Issue("files")
    step(0)
    layers = [parse(f) for f in files]
    parcels, sites = roles(layers, named=bool(q.site_label))
    site_example = sites.site_example
    specified = q if isinstance(q, BufferQuery) else None
    if specified and specified.sites_format == "csv" and not sites.name.lower().endswith(".csv"):
        raise Issue("sites_format")
    if specified and specified.source is not None:
        source_layers(layers, specified.source)
        if specified.epsg in (4326, 4490):
            raise Issue("metric_required")
        if specified.shared_crs and specified.epsg != specified.source:
            raise Issue("target_conflict")
    # The parcel file may mention a different kind of feature in its name.
    # Only the layer used for distances can conflict with the requested target.
    reference = _layer_file(layers, sites)
    categories = set(re.findall(SITE, reference["name"]))
    if q.site_label and categories.difference({q.site_label}):
        raise Issue("site_conflict")
    try:
        for layer in layers:
            check_source(layer, calculation=specified.epsg if specified else None)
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
    water_index = sh.STRtree(sites.items)
    west, _, east, _ = sh.total_bounds(parcels.items)
    center = (west + east) / 2
    selected = {
        key: geom
        for key, geom in zip(parcels.keys, parcels.items, strict=True)
        if q.side == "all" or q.side == ("east" if geom.centroid.x >= center else "west")
    }
    result_split = None
    if split:
        if selected:
            result_split = partition(
                sites.items,
                selected,
                q.radius,
                export_uncovered=bool(specified and specified.export_uncovered),
            )
            zone = result_split.zone
        else:
            # An empty side still shows the target buffer on the map.
            zone = buffer_zone(sites.items, q.radius)
    else:
        # The proximity preview includes tangencies and uses its original display grid.
        zone = sh.union_all([g.buffer(q.radius, quad_segs=64) for g in sites.items], grid_size=0.001)
        if zone.is_empty or not zone.is_valid:
            raise Issue("params")
    parts = {part.key: part for part in result_split.parts} if result_split else {}
    rows: list[Json] = []
    objects: list[Json] = []
    uncovered: list[tuple[str, Any]] = []
    coverage: list[tuple[str, Any]] = []
    for key, g in zip(parcels.keys, parcels.items, strict=True):
        distance = float(g.distance(sites.items[water_index.nearest(g)]))
        hit = key in selected and distance <= q.radius
        record: Json = {"id": key, "area": g.area, "distance": distance}
        obj: Json = {"id": key, "geometry": mapping(g)}
        if split and key in selected:
            part = parts[key]
            record.update(covered=part.covered, remaining=part.remaining)
            if part.uncovered is not None:
                uncovered.append((key, part.uncovered))
            hit = part.coverage is not None
            if part.coverage is not None:
                # Preserve the map and package geometry order used by earlier project versions.
                positive = sh.union_all(list(part.coverage.geoms))
                obj["coverage"] = mapping(positive)
                if specified and specified.export_coverage:
                    shape = sh.MultiPolygon([positive]) if positive.geom_type == "Polygon" else positive
                    if not math.isclose(shape.area, part.covered, rel_tol=1e-8, abs_tol=1e-5):
                        raise Issue("balance")
                    coverage.append((key, shape))
            rows.append(record)
        elif hit:
            rows.append(record)
        obj["hit"] = hit
        objects.append(obj)
    if not split:
        rows.sort(key=lambda x: (x["distance"], x["id"]))
    area = math.fsum(row["area"] for row in rows)
    notices = [zh.PROJECTION.format(code=plane), zh.BUFFER_NOTE if split else zh.BUFFER]
    if specified and specified.source is not None:
        notices.insert(
            0, zh.GRID_DECLARATION.format(source=specified.source, epsg=plane, name=reference["name"])
        )
        if specified.shared_crs:
            notices.append(zh.GRID_SHARED)
        if plane == 3857:
            notices.append(zh.GRID_WEB)
        elif plane in VECTOR_MERCATOR:
            notices.append(zh.GRID_MERCATOR)
    if any(v.assumed for v in layers):
        notices.insert(0, zh.ASSUMPTION)
    for layer in layers:
        notices.extend(layer.notes())
    if q.side != "all":
        notices.append(zh.SIDE_NOTE)
    result: Json = {
        "analysis": "buffer" if split else "near",
        "referenceFile": reference,
        **({"siteExample": True} if site_example else {}),
        **({"parcelExample": True} if parcels.parcel_example else {}),
        **({"demo": True} if site_example or parcels.parcel_example else {}),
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
    if all("Polygon" in item.geom_type for item in sites.items):
        result["parcelFile"] = _layer_file(layers, parcels)
        notices.append(
            zh.POLYGON_ROLES.format(parcels=result["parcelFile"]["name"], reference=reference["name"])
        )
    if (
        not split
        and not q.site_label
        and (
            categories.difference({zh.WATER_SITE})
            or (q.title == zh.TITLE and not categories and not site_example)
        )
    ):
        # Legacy callers do not supply a site label. The role of a reference
        # layer is known, but its real-world use cannot be proven by a filename.
        result["referenceReview"] = reference["name"]
        if q.title == zh.TITLE:
            result["query"]["title"] = zh.NEAR_TITLE
        notices.append(zh.REFERENCE_REVIEW.format(name=reference["name"]))
    if specified and specified.source is not None:
        result["sourceCrs"] = specified.source
        if guide:
            result["projectionGuide"] = guide
            notices.append(
                comparison(
                    parameters({"source": specified.source, "epsg": plane, "radius": q.radius}), guide
                )
            )
    if split:
        result["rowOrder"] = "source"
        covered = result_split.covered if result_split else 0.0
        remaining = result_split.remaining if result_split else 0.0
        if specified and specified.export_uncovered:
            result.update(geopackage=uncovered_layer(plane, uncovered), uncoveredCount=len(uncovered))
            notices.append(
                zh.UNCOVERED.format(count=len(uncovered))
                if uncovered
                else zh.UNCOVERED_EMPTY
                if rows
                else zh.UNCOVERED_NONE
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
            outside=result_split.outside if result_split else zone.area,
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
