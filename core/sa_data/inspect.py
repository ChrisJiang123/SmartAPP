"""Non-mutating checks shared with the spatial commands."""

import hashlib
from collections.abc import Callable

import shapely as sh  # type: ignore[import-untyped]
import tifffile as tif
from pyproj.exceptions import ProjError
from sa_crs.plane import vector_base
from sa_spec import zh
from sa_spec.models import (
    BandQuery,
    CoordinateIssue,
    DetailedIssue,
    File,
    Issue,
    Json,
    Reply,
    VectorCheckQuery,
)
from shapely.errors import GEOSException  # type: ignore[import-untyped]

from sa_data.bands import band_report, open_scene, overview_notices
from sa_data.geopackage import overview
from sa_data.ndvi import grid, index_calibration
from sa_data.parcel_geometry import overlap
from sa_data.parcels import check_vector_layer, parse, source_layers


def check_index_calibration(page: tif.TiffPage, report: Json, notes: list[str]) -> None:
    # Unselected layers may be unrelated measurements with different units.
    if not (chosen := report["selected"]):
        return
    try:
        red, nir = index_calibration(page, chosen["red_band"], chosen["nir_band"])
    except Issue as exc:
        if str(exc) != "calibration":
            raise
        report.setdefault("issues", []).append("calibration")
        notes.append(zh.ERRORS["calibration"])
    else:
        report["calibration"] = {"red": red, "nir": nir}


def inspect_bands(q: BandQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    step(0)
    with open_scene(files) as (raw, page, mask):
        report = band_report(q, page, step, mask)
        notes = overview_notices(page)
        # Band identification remains useful without a valid map. Report the
        # same location error as data.check and rs.ndvi before the user picks.
        try:
            grid(page)
        except DetailedIssue as exc:
            report.update(issues=[str(exc)], detail=exc.notice)
            notes.append(exc.notice)
        check_index_calibration(page, report, notes)
    report.update(sha256=hashlib.sha256(raw).hexdigest(), name=files[0].name)
    return Reply(
        result=report,
        outcome="unchanged",
        notices=notes + ([] if report["selected"] else [zh.BAND_STATS]),
    )


def inspect_raster(files: list[File], step: Callable[[int], None]) -> Reply:
    step(0)
    issues: list[str] = []
    notes: list[str] = []
    with open_scene(files) as (raw, page, mask):
        notes.extend(overview_notices(page))
        report = band_report(BandQuery(), page, step, mask, inspection=True)
        report.update(sha256=hashlib.sha256(raw).hexdigest(), name=files[0].name)
        w, h, count = page.imagewidth, page.imagelength, page.samplesperpixel
        info: Json = {"name": files[0].name, "count": count, "kinds": ["TIFF"], "issues": issues}
        summary = zh.RASTER_SIZE.format(count=count, width=w, height=h)
        try:
            frame = grid(page)
        except Issue as exc:
            issues.append(str(exc))
            summary += zh.ERRORS[str(exc)]
            if isinstance(exc, DetailedIssue):
                info["detail"] = exc.notice
                notes.append(exc.notice)
        else:
            info.update(crs=frame.code, bounds=frame.extent, cellSize=[frame.dx, frame.dy])
            summary += zh.RASTER_GRID.format(crs=frame.code, dx=frame.dx, dy=frame.dy)
            notes.append(zh.RASTER_BOUNDS.format(bounds=", ".join(f"{x:.12g}" for x in frame.extent)))
        valid = [row["stats"]["valid"] for row in report["layers"]]
        missing = w * h * count - sum(valid)
        info["invalidSamples"] = missing
        if missing:
            notes.append(zh.RASTER_MISSING.format(n=missing))
        check_index_calibration(page, report, notes)
        invalid_calibration = "calibration" in report.get("issues", [])
        if invalid_calibration:
            issues.append("calibration")
        if 0 in valid:
            issues.append("raster_empty")
            empty = "、".join(str(i) for i, n in enumerate(valid, 1) if n == 0)
            summary += (zh.EMPTY_AND_CALIBRATION if invalid_calibration else zh.RASTER_EMPTY).format(
                layers=empty
            )
        elif invalid_calibration:
            summary += zh.ERRORS["calibration"]
    return Reply(
        outcome="unchanged",
        result={"layers": [info], "issues": issues, "bands": report, "summary": summary},
        notices=notes,
    )


def attribute_report(fields: list[Json | None]) -> Json:
    names = {name for row in fields if row for name in row}
    missing = empty = 0
    first_missing = first_empty = None
    for i, props in enumerate(fields, 1):
        if props is None or len(props) < len(names):
            missing += 1
            first_missing = first_missing or i
        if props is None or any(
            v is None or (isinstance(v, str) and not v.strip()) for v in props.values()
        ):
            empty += 1
            first_empty = first_empty or i
    return {
        "columns": len(names),
        "missingRows": missing,
        "firstMissing": first_missing,
        "emptyRows": empty,
        "firstEmpty": first_empty,
    }


def examine(file: File, query: VectorCheckQuery | None = None) -> Json:
    package = file.name.lower().endswith(".gpkg")
    if package and not (query and query.source):
        return overview(file)
    report: Json = {"name": file.name, "issues": []}
    issues: list[str] = report["issues"]
    try:
        layer = parse(file)
        bounds = [float(x) for x in sh.total_bounds(layer.items)]
        report.update(
            count=len(layer.items),
            crs=layer.code,
            assumed=layer.assumed,
            kinds=sorted({g.geom_type for g in layer.items}),
            bounds=bounds,
        )
        if layer.site_example:
            report["siteExample"] = True
        if layer.parcel_example:
            report["parcelExample"] = True
        report["identifierSources"] = layer.identifier_sources
        if conflict := layer.conflict(report):
            issues.append("duplicate")
            report["detail"] = conflict
        fields = layer.attributes
        if notes := layer.notes():
            report["notes"] = notes
        attributes = attribute_report(fields)
        if not package:
            report["attributes"] = attributes
        if attributes["missingRows"]:
            issues.append("fields")
            report.setdefault("notes", []).append(zh.FIELD_MISSING.format(**attributes))
        if attributes["emptyRows"]:
            issues.append("nulls")
            report.setdefault("notes", []).append(zh.FIELD_EMPTY.format(**attributes))
        if all("Polygon" in kind for kind in report["kinds"]) and (
            message := overlap(layer.items, layer.name)
        ):
            issues.append("overlap")
            report["detail"] = report.get("detail", "") + message
        # Identifier and topology checks use the original coordinates, even on a CRS mismatch.
        if query and query.source:
            source_layers([layer], query.source)
            report.update(crs=layer.code, assumed=layer.assumed)
        report.update(check_vector_layer(layer, query.epsg if query else None))
    except CoordinateIssue as exc:
        issues.append(str(exc))
        if all(item.geom_type in ("Point", "MultiPoint") for item in layer.items):
            issues.append("crs")
        report["detail"] = report.get("detail", "") + exc.notice
    except DetailedIssue as exc:
        issues.append(str(exc))
        report["detail"] = report.get("detail", "") + exc.notice
    except Issue as exc:
        issues.append(str(exc))
    except ProjError:
        issues.append("crs")
    except (GEOSException, ArithmeticError, ValueError):
        issues.append("geometry")
    return report


def parcel_check(q: VectorCheckQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    if len(files) != 1 or not files[0].name.lower().endswith((".json", ".geojson", ".gpkg", ".shp")):
        raise Issue("parcel_input")
    step(0)
    layer = parse(files[0], parcel=True)
    if any("Polygon" not in geom.geom_type for geom in layer.items):
        raise Issue("parcel_input")
    step(1)
    if detail := layer.conflict():
        raise DetailedIssue("duplicate", detail)
    if q.source:
        source_layers([layer], q.source)
    projected = check_vector_layer(layer, q.epsg)
    if detail := overlap(layer.items, layer.name):
        raise DetailedIssue("overlap", detail)
    bounds = [float(v) for v in sh.total_bounds(layer.items)]
    count = len(layer.items)
    info = {
        **projected,
        "name": layer.name,
        "count": count,
        "bounds": bounds,
        "crs": layer.code,
        "assumed": layer.assumed,
        "issues": [],
        "kinds": sorted({g.geom_type for g in layer.items}),
    }
    if layer.parcel_example:
        info["parcelExample"] = True
    if layer.identifier_sources:
        info["identifierSources"] = layer.identifier_sources
    answer = zh.PARCEL_CHECKED.format(count=count, code=layer.code) + layer.extent_warning
    if layer.assumed:
        answer += zh.ASSUMPTION
    step(2)
    return Reply(
        outcome="unchanged",
        result={"layers": [info], "summary": answer, "issues": []},
        notices=[zh.ATTACHMENT_BOUNDS.format(*(format(v, ".10g") for v in bounds)), *layer.notes()],
    )


def inspect(q: VectorCheckQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    if not files:
        raise Issue("missing")
    step(0)
    layers = [examine(f, q) for f in files]
    step(1)
    issues = list(dict.fromkeys(code for layer in layers for code in layer["issues"]))
    if len({vector_base(l["crs"]) for l in layers if "crs" in l}) > 1 and "crs" not in issues:
        issues.append("crs")
    notes = []
    for layer in layers:
        prefix = layer["name"]
        if len(layers) > 1 and layer.get("summary"):
            prefix += " · " + layer["summary"]
        if "crs" in layer:
            prefix += zh.LAYER.format(
                count=layer["count"],
                code=layer["crs"],
                kinds="/".join(layer["kinds"]),
                bounds=", ".join(format(c, ".10g") for c in layer["bounds"]),
            )
        notes.append(prefix)
        notes.extend(layer.get("notes", []))
        if layer.get("assumed"):
            notes.append(zh.ASSUMPTION)
        if "detail" in layer:
            notes.append(layer["detail"])
        notes.extend(
            zh.ERRORS[c]
            for c in layer["issues"]
            if c not in ("crs", "web_extent", "source_conflict") or "detail" not in layer
        )
    result: Json = {"issues": issues, "layers": layers}
    if q.source and not issues and any(f.name.lower().endswith(".gpkg") for f in files):
        # Selected parcel layers expose their identifiers, not a complete attribute table.
        result["summary"] = zh.GPKG_VECTOR_INSPECTED.format(
            layers=len(layers), count=sum(l["count"] for l in layers)
        )
    elif any("summary" in value for value in layers):
        result["summary"] = layers[0]["summary"] if len(layers) == 1 else zh.GPKG_CHECKED
    return Reply(
        outcome="unchanged",
        result=result,
        notices=list(dict.fromkeys(notes)),
    )
