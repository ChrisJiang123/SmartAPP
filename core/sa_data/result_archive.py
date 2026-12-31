"""Deterministic exploratory exports, read back before returning the archive."""

import csv
import io
import json
from collections.abc import Iterable
from itertools import chain
from zipfile import BadZipFile, ZipFile, ZipInfo

import numpy as np
from sa_spec import zh
from sa_spec.area import coverage_percent
from sa_spec.models import Issue, Json

from sa_data.formats import csv_bytes, needs_escape


def checked_table(header: Iterable[str], rows: Iterable[Iterable[object]]) -> bytes:
    # A streaming reader can reuse its row buffer. Freeze each record before advancing.
    labels = tuple(header)
    originals = [tuple(row) for row in rows]
    raw = csv_bytes(labels, originals)
    if not raw.startswith(b"\xef\xbb\xbf"):
        raise Issue("integrity")
    try:
        stream = io.StringIO(raw.decode("utf-8-sig"), newline="")
        reader = csv.reader(stream, strict=True)
        for fields, expected in zip(reader, chain((labels,), originals), strict=True):
            if len(fields) != len(labels):
                raise Issue("integrity")
            for actual, value in zip(fields, expected, strict=True):
                if isinstance(value, str) and needs_escape(value):
                    if not actual.startswith("'"):
                        raise Issue("integrity")
                    actual = actual[1:]
                if actual != ("" if value is None else str(value)):
                    raise Issue("integrity")
    except (ValueError, csv.Error) as exc:
        raise Issue("integrity") from exc
    return raw


def canonical(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode()


def restore_lengths(result: Json, *, vector: bool = False) -> None:
    """Reproduce project rows from before 0.0.74 (hypot) or 0.0.258 (vector abs)."""
    rows = result["rows"]
    east = np.asarray([r["deltaE"] for r in rows])
    north = np.asarray([r["deltaN"] for r in rows])
    lengths = np.abs(east + 1j * north) if vector else np.hypot(east, north)
    stats = result["stats"]
    split = stats["controls"]
    for record, length in zip(rows, lengths, strict=True):
        record["horizontal"] = float(length)
    stats["controlRmse"] = float(np.sqrt(np.mean(lengths[:split] ** 2)))
    stats["checkRmse"] = float(np.sqrt(np.mean(lengths[split:] ** 2)))


def survey_package(result: Json) -> bytes:
    checks = [r for r in result["rows"] if r["role"] == "check"]
    stats = result["stats"]
    fit = result["fit"]
    parameters = {
        "source_origin_xy": fit["sourceOrigin"],
        "reference_origin_xy": fit["targetOrigin"],
        "formula": "XY_ref = O_ref + [[a,-b],[b,a]] @ (XY_source - O_source); z_ref = z_source + dz",
        "a": fit["a"],
        "b": fit["b"],
        "scale": fit["scale"],
        "angle_degrees": fit["angle"],
        "dz": fit["dh"],
        "controls": stats["controls"],
        "checks": stats["checks"],
        "epsg": result["crs"],
        "datum": result["query"]["datum"],
    }
    if "inputColumns" in result:
        parameters["input_columns"] = result["inputColumns"]
    if result.get("demo"):
        parameters["sample_only"] = True
    files = {
        "residuals.csv": checked_table(
            ["check_id", "dx_m", "dy_m", "dz_m", "radial_m"],
            ([r["id"], r["deltaE"], r["deltaN"], r["deltaH"], r["horizontal"]] for r in checks),
        ),
        "check_distribution.csv": checked_table(
            ["check_id", "position", "outside_m"],
            ([r["id"], r["position"], r["outsideM"]] for r in checks),
        ),
        "transform.json": canonical(parameters),
    }
    return bundle(files)


def _rounded_boundary(
    row: Json, area: float, covered: float, percent: float, remaining: float
) -> str | None:
    # Use the same endpoint values that actually go into parcels.csv.
    if area == 0 and row["area"] > 0:
        return zh.ZIP_AREA_ZERO
    if covered == 0 and row["covered"] > 0:
        return zh.ZIP_COVERED_ZERO
    if remaining == 0 and row["remaining"] > 0:
        return zh.ZIP_REMAINING_ZERO
    if percent == 0 and row["covered"] > 0:
        return zh.ZIP_PERCENT_ZERO
    if percent == 100 and row["remaining"] > 0:
        return zh.ZIP_PERCENT_FULL
    return None


def buffer_package(
    rows: list[Json],
    coverage: bytes,
    missing: bytes | None,
    *,
    site_example: bool = False,
    parcel_example: bool = False,
) -> tuple[bytes, list[str]]:
    # Four decimals for areas and three for percent, as in archive B vector.
    # Keep loss reports outside the archive so old downloads are reproducible.
    count = 0
    example = ""

    def parcels() -> Iterable[Iterable[object]]:
        nonlocal count, example
        for row in rows:
            area = round(row["area"], 4)
            covered = round(row["covered"], 4)
            percent = round(coverage_percent(row["area"], row["covered"]), 3)
            remaining = round(row["remaining"], 4)
            if reason := _rounded_boundary(row, area, covered, percent, remaining):
                if not count:
                    example = zh.ZIP_EXAMPLE.format(id=row["id"], reason=reason)
                count += 1
            yield row["id"], area, covered, percent, remaining

    metrics = checked_table(
        ["parcel_id", "area_m2", "covered_m2", "percent", "uncovered_m2"],
        parcels(),
    )
    files = {"coverage.gpkg": coverage, "parcels.csv": metrics}
    if missing is not None:
        files["uncovered.gpkg"] = missing
    if site_example or parcel_example:
        warning = (
            zh.VECTOR_EXAMPLE_SHORT
            if site_example and parcel_example
            else (zh.SITE_EXAMPLE if site_example else zh.PARCEL_EXAMPLE)
        )
        files["sample.txt"] = warning.encode("utf-8-sig")
    losses = [zh.ZIP_ROUNDED.format(count=count, example=example)] if count else []
    return bundle(files), losses


def ndvi_package(result: Json, geotiff: bytes) -> bytes:
    q = result["query"]
    stats = result["stats"]
    row = {
        "red_band": q["red_band"],
        "nir_band": q["nir_band"],
        "total": stats["total"],
        "valid": stats["valid"],
        "nodata": result["validity"]["nodata"],
        "min": stats["min"],
        "max": stats["max"],
        "mean": stats["mean"],
        "outside_range": stats["outside"],
        "red_only": stats["redInvalid"],
        "nir_only": stats["nirInvalid"],
        "both": stats["bothInvalid"],
        "zero_denominator": stats["zero"],
        "unstable_denominator": stats["unstable"],
    }
    files = {"ndvi.tif": geotiff, "ndvi.csv": checked_table(list(row), [list(row.values())])}
    if result.get("sampleScenes"):
        files["sample.txt"] = zh.NDVI_EXAMPLE.encode("utf-8-sig")
    if labelled := result.get("labelledBands"):
        files["band_review.txt"] = zh.NDVI_REVIEWED.format(
            **labelled, red=q["red_band"], nir=q["nir_band"]
        ).encode("utf-8-sig")
    return bundle(files)


def bundle(files: dict[str, bytes]) -> bytes:
    if not files or not all(files.values()):
        raise Issue("integrity")
    stream = io.BytesIO()
    try:
        with ZipFile(stream, "w") as output:
            for name, content in files.items():
                output.writestr(ZipInfo(name), content)
        # Check the stored bytes without allocating another image-sized buffer.
        with ZipFile(stream) as saved:
            if saved.namelist() != list(files):
                raise Issue("integrity")
            for name, content in files.items():
                if saved.getinfo(name).file_size != len(content):
                    raise Issue("integrity")
                offset = 0
                with saved.open(name) as entry, memoryview(content) as expected:
                    while block := entry.read(128 * 1024):
                        end = offset + len(block)
                        if block != expected[offset:end]:
                            raise Issue("integrity")
                        offset = end
                if offset != len(content):
                    raise Issue("integrity")
    except (BadZipFile, EOFError, OSError) as exc:
        raise Issue("integrity") from exc
    return stream.getvalue()
