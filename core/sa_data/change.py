"""Two aligned TIFFs, with explicit time order, band, and absolute threshold."""

import base64
import hashlib
from collections.abc import Callable
from io import DEFAULT_BUFFER_SIZE, BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZIP_STORED, ZipFile, ZipInfo

import numpy as np
import tifffile as tif
from numpy.typing import NDArray
from sa_spec import zh
from sa_spec.models import (
    ChangeQuery,
    DetailedIssue,
    File,
    Issue,
    Json,
    PairInspection,
    Reply,
    ZonalQuery,
)

from sa_data.bands import check_block, check_layers, metadata, open_scene, overview_notices, samples
from sa_data.change_review import verify_change
from sa_data.formats import needs_escape
from sa_data.ndvi import (
    Calibration,
    Grid,
    Values,
    calibration,
    display_sample,
    geotiff,
    grid,
    png_preview,
)
from sa_data.pair_review import IntegerCheck, integer_cutoff, reference
from sa_data.pixel_table import PAIR, change_table, rounding_losses
from sa_data.raster_review import write_checked
from sa_data.sample_raster import pair_examples
from sa_data.shp import normalize
from sa_data.zonal import Zonal, balance_rows, csv_rows
from sa_data.zone_review import ZoneReview


def check_storage(page: tif.TiffPage) -> None:
    if page.axes not in ("YX", "YXS", "SYX") or page.dtype is None or page.dtype.kind not in "iuf":
        raise Issue("pair")
    check_block(page)


def integer_check(
    left: tif.TiffPage, right: tif.TiffPage, cal: Calibration, q: ChangeQuery
) -> IntegerCheck | None:
    a, b = left.dtype, right.dtype
    if a is None or b is None:
        raise Issue("pair")
    if a.kind not in "iu" or b.kind not in "iu":
        return None
    return IntegerCheck(
        q.band, max(a.itemsize, b.itemsize) == 8, integer_cutoff(cal.declared["scale"], q.threshold)
    )


def read_band(page: tif.TiffPage, mask: tif.TiffPage | None, band: int, period: str) -> Values:
    check_storage(page)
    result = np.full((page.imagelength, page.imagewidth), np.nan)
    try:
        for _, y, x, cells in samples(page, mask, bands=(band,)):
            h, w = cells.shape
            result[y : y + h, x : x + w] = cells
    except DetailedIssue as exc:
        raise DetailedIssue(
            str(exc), zh.RASTER_PERIOD_PIXELS.format(period=period, detail=exc.notice)
        ) from exc
    return result


def compare(
    before: Values,
    after: Values,
    scale: float,
    limit: float,
    step: Callable[[int], None],
    zones: Zonal | None = None,
) -> tuple[Values, NDArray[np.uint8], Json]:
    counts = np.zeros(4, dtype=np.int64)
    classes = np.full(before.shape, 255, dtype=np.uint8)
    windows = 0
    for y in range(0, before.shape[0], 256):
        for x in range(0, before.shape[1], 256):
            step(2)
            windows += 1
            tile = np.s_[y : y + 256, x : x + 256]
            a, b = before[tile], after[tile]
            flags = (~np.isfinite(a)).astype(np.uint8)
            flags[~np.isfinite(b)] |= 2
            counts += np.bincount(flags.ravel(), minlength=4)
            valid = flags == 0
            with np.errstate(invalid="ignore", over="ignore"):
                delta = (b - a) * scale
            if not np.isfinite(delta[valid]).all():
                raise Issue("pair_overflow")
            delta[~valid] = np.nan
            after[tile] = delta
            classes[tile] = np.where(
                ~valid, 255, np.where(delta >= limit, 1, np.where(delta <= -limit, 2, 0))
            )
            if zones is not None:
                zones.add(x, y, classes[tile], flags)
    if not counts[0]:
        raise Issue("pair_empty")
    stats: Json = dict(zip(PAIR, counts.tolist(), strict=True))
    for value, key in enumerate(("stable", "increase", "decrease")):
        stats[key] = int(np.count_nonzero(classes == value))
    stats.update(
        windows=windows,
        invalid=int(before.size) - stats["valid"],
        changed=stats["increase"] + stats["decrease"],
    )
    return after, classes, stats


def class_area(key: str, count: int, pixel_area: float) -> float:
    # The archived pixels.csv rounds NumPy counts for measured classes, but
    # rounds a Python integer difference for invalid cells. Halfway values differ.
    if key == "invalid":
        return round(count * pixel_area, 6)
    return float(round(np.int64(count) * pixel_area, 6))


def archive(
    delta: Values,
    classes: NDArray[np.uint8],
    plane: Grid,
    q: ChangeQuery,
    stats: Json,
    zones: Json | None,
    validity: Json,
    examples: dict[str, str],
    calibration_records: Json,
) -> tuple[str, int]:
    checked = 0
    buffer = BytesIO()
    digests: dict[str, bytes] = {}
    with ZipFile(buffer, "w", compression=ZIP_STORED) as bundle:
        if zones is not None:
            bundle.writestr(ZipInfo("zonal.csv"), csv_rows(zones))
            bundle.writestr(ZipInfo("zonal_balance.csv"), balance_rows(zones))
        warning = zh.change_example(examples, bool(zones and zones.get("parcelExample")))
        if warning:
            bundle.writestr(ZipInfo("sample.txt"), warning.encode("utf-8-sig"))
        for name, data, missing, description in (
            ("change.tif", classes, "255", "0 stable, 1 increase, 2 decrease, 255 invalid"),
            ("difference.tif", delta, "nan", "(after - before) * common_scale"),
        ):
            tags = ET.Element("GDALMetadata")
            for key, value in (
                ("DESCRIPTION", description),
                ("classes" if name == "change.tif" else "formula", description),
                ("threshold", np.format_float_positional(q.threshold, trim="-")),
                ("band", q.band),
                ("common_scale", stats["scale"]),
                ("common_offset", calibration_records["before"]["offset"]),
                # Source values are descriptive tags, not new scale/offset instructions for GDAL.
                *(
                    (f"{side}_{key}_source", calibration_records[side][key + "Source"])
                    for side in ("before", "after")
                    for key in ("scale", "offset")
                ),
            ):
                ET.SubElement(tags, "Item", name=key).text = str(value)
            raw, tiles = write_checked(geotiff, data, plane, tags, missing)
            checked += tiles
            digests[name] = hashlib.sha256(raw).digest()
            bundle.writestr(ZipInfo(name), raw)
        rows = ["class,pixels,area_m2"]
        rows.extend(
            f"{key},{stats[key]},{class_area(key, stats[key], stats['pixelArea'])}"
            for key in ("stable", "increase", "decrease", "invalid")
        )
        bundle.writestr(ZipInfo("pixels.csv"), "\r\n".join(rows) + "\r\n")
        fields = ("class", "pixels", "area_m2", "grid_percent")
        rows = [",".join(fields)]
        rows.extend(",".join(str(row[key]) for key in fields) for row in validity["rows"])
        bundle.writestr(ZipInfo("validity.csv"), "\r\n".join(rows) + "\r\n")
    verify_change(buffer, digests, stats, zones, validity, examples)
    return base64.b64encode(buffer.getvalue()).decode(), checked


def check_pair_grid(left: Grid, right: Grid, a: tif.TiffPage, b: tif.TiffPage) -> None:
    diff = []
    if left.code != right.code:
        diff.append(zh.PAIR_CODE.format(a=left.code, b=right.code))
    if a.imagewidth != b.imagewidth or a.imagelength != b.imagelength:
        diff.append(
            zh.PAIR_SHAPE.format(w1=a.imagewidth, h1=a.imagelength, w2=b.imagewidth, h2=b.imagelength)
        )
    if (left.dx, left.dy) != (right.dx, right.dy):
        diff.append(zh.PAIR_CELL.format(dx1=left.dx, dy1=left.dy, dx2=right.dx, dy2=right.dy))
    e1, _, _, n1 = left.extent
    e2, _, _, n2 = right.extent
    if (e1, n1) != (e2, n2):
        diff.append(zh.PAIR_ORIGIN.format(e1=e1, n1=n1, e2=e2, n2=n2))
    if diff:
        raise DetailedIssue("pair_grid", zh.PAIR_GRID_DETAIL.format(differences="，".join(diff)))


def check_pair_calibration(first: Calibration, second: Calibration, band: int) -> None:
    a, b = first.record, second.record
    diff = []
    for key, template in (("scale", zh.PAIR_SCALE), ("offset", zh.PAIR_OFFSET)):
        if a[key] != b[key]:
            diff.append(template.format(a=a[key], b=b[key]))
        elif first.declared[key] != second.declared[key]:
            diff.append(zh.PAIR_ROUNDED[key])
    if a["unit"] != b["unit"]:
        diff.append(zh.PAIR_UNIT)
    if diff:
        raise DetailedIssue(
            "pair_calibration", zh.PAIR_BAND_DETAIL.format(band=band, differences="，".join(diff))
        )


def scene_grid(page: tif.TiffPage, index: int) -> Grid:
    try:
        return grid(page)
    except DetailedIssue as exc:
        notice = zh.RASTER_PERIOD_ERROR.format(period=zh.RASTER_PERIOD[index], detail=exc.notice)
        raise DetailedIssue(str(exc), notice) from exc


def band_record(cal: Json) -> Json:
    # Keep private text inside the reader. Presence and agreement are enough for inspection.
    return {
        **{k: cal[k] for k in ("band", "scale", "offset", "unit", "scaleSource", "offsetSource")},
        "descriptionPresent": bool(cal["description"].strip()),
    }


def pair_metadata(ca: Json, cb: Json) -> Json:
    before, after = band_record(ca), band_record(cb)
    return {
        "before": before,
        "after": after,
        "descriptionMatch": ca["description"] == cb["description"]
        if before["descriptionPresent"] and after["descriptionPresent"]
        else None,
    }


def common_grid(a: tif.TiffPage, b: tif.TiffPage, step: Callable[[int], None]) -> Grid:
    left, right = scene_grid(a, 0), scene_grid(b, 1)
    check_pair_grid(left, right, a, b)
    step(1)
    return left


def selected_pair(
    a: tif.TiffPage, b: tif.TiffPage, band: int, same: bool, step: Callable[[int], None]
) -> tuple[Grid, Calibration, Calibration, list[str]]:
    left = common_grid(a, b, step)
    if band > min(a.samplesperpixel, b.samplesperpixel):
        raise Issue("band_range")
    for page in (a, b):
        check_storage(page)
        metadata(page, False)
    first, second = calibration(a, band, pair=True), calibration(b, band, pair=True)
    check_pair_calibration(first, second, band)
    ca, cb = first.record, second.record
    notes = overview_notices(a) or overview_notices(b)
    if same:
        notes.append(zh.CHANGE_SAME)
    if not (ca["unit"] or "").strip():
        notes.append(zh.CHANGE_UNITS)
    if (
        ca["description"] != cb["description"]
        and ca["description"].strip()
        and cb["description"].strip()
    ):
        notes.append(zh.PAIR_DESCRIPTION)
    for period, cal in zip(zh.RASTER_PERIOD, (ca, cb), strict=True):
        if cal["defaulted"]:
            notes.append(
                zh.calibration_defaults(
                    period, cal["scaleSource"] == "default", cal["offsetSource"] == "default"
                )
            )
    return left, first, second, notes


def split_zonal(
    files: list[File], readings: list[Json]
) -> tuple[list[File], list[File], File, list[str]]:
    # Normalize only vector sidecars. The two images retain their original order.
    vectors = [f for f in files if not f.name.lower().endswith((".tif", ".tiff"))]
    images = [f for f in files if f.name.lower().endswith((".tif", ".tiff"))]
    if len(images) != 2 or not vectors:
        raise Issue("zonal_input")
    layers, notes = normalize(vectors, readings=readings)
    if len(layers) != 1 or not layers[0].name.lower().endswith((".geojson", ".json", ".shp", ".gpkg")):
        raise Issue("zonal_input")
    return images, vectors, layers[0], notes


def vector_record(file: File) -> Json:
    text = file.name.lower().endswith((".geojson", ".json"))
    digest = hashlib.sha256()
    size = 0
    # Batch validation has checked Base64. Hash each original sidecar without a second full decode.
    stride = 4 * DEFAULT_BUFFER_SIZE
    for i in range(0, len(file.content), stride):
        part = file.content[i : i + stride]
        raw = part.encode() if text else base64.b64decode(part, validate=True)
        digest.update(raw)
        size += len(raw)
    return {"name": file.name, "bytes": size, "sha256": digest.hexdigest()}


def inspect_pair(q: PairInspection, files: list[File], step: Callable[[int], None]) -> Reply:
    if len(files) <= 2 and q.source is None:
        return inspect_images(q, files, step)
    images, vectors, parcel, notes = split_zonal(files, [])
    report = inspect_images(q, images, step)
    result = report.result
    grid_info = Grid(result["crs"], result["bounds"], *result["cellSize"])
    zones = Zonal(parcel, q.source, grid_info, result["width"], result["height"])
    if q.source is None:
        reason = zh.ZONAL_GPKG if zones.gpkg else zh.ZONAL_PRJ
        report.notices.append(reason.format(code=zones.source))
    if zones.reference_warning:
        report.notices.insert(0, zones.reference_warning)
    report.notices.extend(zones.notes)
    report.notices.extend(notes)
    result.update(
        parcelCount=len(zones.keys),
        source=zones.source,
        parcelInputs=[vector_record(f) for f in vectors],
    )
    band_info = ""
    if q.band is not None:
        meta = result["bandMetadata"]
        missing = any(
            meta[role][field] == "default"
            for role in ("before", "after")
            for field in ("scaleSource", "offsetSource")
        )
        band_info = (zh.PAIR_PARCEL_DEFAULT if missing else zh.PAIR_PARCEL_SELECTED).format(band=q.band)
    result["summary"] = zh.PAIR_PARCEL_SUMMARY.format(band_info=band_info, **result)
    return report


def inspect_images(q: PairInspection, files: list[File], step: Callable[[int], None]) -> Reply:
    if len(files) != 2:
        raise Issue("pair")
    step(0)
    with open_scene([files[0]]) as (raw_a, a, _), open_scene([files[1]]) as (raw_b, b, _):
        inputs = [
            {"name": file.name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
            for file, raw in zip(files, (raw_a, raw_b), strict=True)
        ]
        if q.band is None:
            shared = common_grid(a, b, step)
            for page in (a, b):
                check_storage(page)
                metadata(page, False)
            counts = [a.samplesperpixel, b.samplesperpixel]
            notices = overview_notices(a) or overview_notices(b)
            if raw_a == raw_b:
                notices.append(zh.CHANGE_SAME)
            return Reply(
                outcome="unchanged",
                result={
                    "inputs": inputs,
                    "counts": counts,
                    "width": a.imagewidth,
                    "height": a.imagelength,
                    "crs": shared.code,
                    "cellSize": [shared.dx, shared.dy],
                    "bounds": shared.extent,
                    "summary": zh.PAIR_GRID_SUMMARY
                    + zh.PAIR_COUNTS.format(before=counts[0], after=counts[1]),
                },
                notices=notices,
            )
        grid_a, first, second, notes = selected_pair(a, b, q.band, raw_a == raw_b, step)
        ca, cb = first.record, second.record
        result: Json = {
            "band": q.band,
            "bandMetadata": pair_metadata(ca, cb),
            "width": a.imagewidth,
            "height": a.imagelength,
            "crs": grid_a.code,
            "cellSize": [grid_a.dx, grid_a.dy],
            "pixelArea": grid_a.dx * grid_a.dy,
            "bounds": grid_a.extent,
            "inputs": inputs,
            "scale": ca["scale"],
            "offset": ca["offset"],
            "unit": (ca["unit"] or "").strip() or None,
        }
        summary = (
            zh.PAIR_INSPECT_DEFAULT if ca["defaulted"] or cb["defaulted"] else zh.PAIR_INSPECT_SUMMARY
        )
        result["summary"] = summary.format(**result, dx=grid_a.dx, dy=grid_a.dy)
        return Reply(
            outcome="unchanged",
            result=result,
            notices=[
                zh.PAIR_INSPECT_ORDER.format(before=files[0].name, after=files[1].name),
                zh.PAIR_INSPECT_SCALE.format(**result),
                *notes,
            ],
        )


def change(q: ChangeQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    parcels = None
    vector_notes: list[str] = []
    shape_readings: list[Json] = []
    if isinstance(q, ZonalQuery):
        files, _, parcels, vector_notes = split_zonal(files, shape_readings)
    if len(files) != 2 or any(not f.name.lower().endswith((".tif", ".tiff")) for f in files):
        raise Issue("pair")
    step(0)
    with open_scene([files[0]]) as (raw_a, a, ma), open_scene([files[1]]) as (raw_b, b, mb):
        left, first, second, notes = selected_pair(a, b, q.band, raw_a == raw_b, step)
        ca, cb = first.record, second.record
        records = pair_metadata(ca, cb)
        notes.append(zh.PAIR_COMMON.format(scale=ca["scale"], offset=ca["offset"]))
        notes.insert(
            0,
            zh.CHANGE_ORDER.format(
                before=files[0].name, after=files[1].name, band=q.band, threshold=q.threshold
            ),
        )
        zones = (
            Zonal(parcels, q.source, left, a.imagewidth, a.imagelength)
            if parcels and isinstance(q, ZonalQuery)
            else None
        )
        if zones and isinstance(q, ZonalQuery) and q.source is None:
            reason = zh.ZONAL_GPKG if zones.gpkg else zh.ZONAL_PRJ
            notes.append(reason.format(code=zones.source))
        if zones:
            if zones.reference_warning:
                notes.insert(0, zones.reference_warning)
            notes.extend(zones.notes)
        notes.extend(vector_notes)
        check_layers(a.imagewidth, a.imagelength, change=True)
        before = read_band(a, ma, q.band, zh.RASTER_PERIOD[0])
        after = read_band(b, mb, q.band, zh.RASTER_PERIOD[1])
        examples = pair_examples(before, after)
        if examples:
            notes.append(zh.change_example(examples, False))
        review = ZoneReview(zones) if zones else None
        # Signed and unsigned inputs can also be paired. Avoid integer subtraction
        # in either source type, which could wrap before any precision check.
        evidence = reference(
            before, after, ca["scale"], q.threshold, step, review, integers=integer_check(a, b, first, q)
        )
        delta, classes, stats = compare(before, after, ca["scale"], q.threshold, step, zones)
        del before, after
        evidence.verify(delta, classes, stats, step)
        h, w = delta.shape
        pixel_area = left.dx * left.dy
        stats.update(scale=ca["scale"], pixelArea=pixel_area, area=pixel_area * stats["changed"])
        validity = change_table(stats, h * w)
        evidence.metrics(stats, validity, pixel_area, ca["scale"])
        partition = zones.finish(stats) if zones else None
        if review is not None:
            review.verify(partition)
        if zones and zones.parcel_example and partition:
            partition["parcelExample"] = True
        if partition:
            notes.append(zh.ZONAL_RULE.format(shared=partition["shared"]))
            if any(needs_escape(row["id"]) for row in partition["rows"]):
                notes.append(zh.CSV_ID_ESCAPE)
            if partition["partial"]:
                notes.append(zh.ZONAL_PARTIAL.format(count=partition["partial"]))
            if partition["unobserved"]:
                notes.append(zh.ZONAL_UNOBSERVED)
                for status, detail in zh.ZONAL_CAUSES.items():
                    count = sum(row["status"] == status for row in partition["rows"])
                    if count:
                        notes.append(zh.ZONAL_CAUSE_COUNT.format(count=count, detail=detail))
        small, display, losses = display_sample(classes)
        losses.extend(
            rounding_losses(
                validity,
                pixel_area,
                [stats[key] for key in ("stable", "increase", "decrease", "invalid")],
            )
        )
        if any(
            class_area(key, stats[key], pixel_area) != round(stats[key] * pixel_area, 6)
            for key in ("stable", "increase", "decrease")
        ):
            losses.append(zh.CLASS_ROUNDING)
        if display:
            if not np.any(small != 255):
                display["previewWarning"] = "empty"
                losses.append(zh.RASTER_SAMPLE_EMPTY)
            elif stats["changed"] and not np.any((small == 1) | (small == 2)):
                display["previewWarning"] = "stable"
                losses.append(zh.RASTER_SAMPLE_STABLE)
        colors = np.zeros((256, 4), dtype=np.uint8)
        colors[:3] = [[192, 201, 202, 255], [208, 99, 40, 255], [36, 110, 167, 255]]
        preview = png_preview(colors[small])
        step(3)
        payload, checked = archive(
            delta, classes, left, q, stats, partition, validity, examples, records
        )
        rates, metrics = evidence.metrics(stats, validity, pixel_area, ca["scale"])
        return Reply(
            outcome="changed",
            notices=notes,
            losses=losses,
            result={
                **display,
                "analysis": "change",
                "bandMetadata": records,
                **({"parcelExample": True} if zones and zones.parcel_example else {}),
                **({"sampleScenes": examples} if examples else {}),
                **({"demo": True} if examples or (zones and zones.parcel_example) else {}),
                **({"shapeReadings": shape_readings} if shape_readings else {}),
                "query": q.model_dump(),
                "crs": left.code,
                "extent": left.extent,
                "width": w,
                "height": h,
                "stats": stats,
                "count": stats["changed"],
                "rates": rates,
                "metrics": metrics,
                "preview": preview,
                "validity": validity,
                "archive": payload,
                "readback": {"grids": 2, "pixels": 2 * h * w, "tiles": checked},
                **({"zonal": partition, "sourceCrs": zones.source} if zones else {}),
                **({"zonalReference": "gpkg"} if zones and zones.gpkg else {}),
                "unit": (ca["unit"] or "").strip() or None,
            },
        )
