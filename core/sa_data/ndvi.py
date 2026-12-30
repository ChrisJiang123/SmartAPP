"""Single-scene Float64 NDVI. Preserve the declared plane, grid and original input."""

import base64
import hashlib
import math
import struct
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
from xml.etree import ElementTree as ET

import numpy as np
import tifffile as tif
from numpy.typing import NDArray
from pyproj.exceptions import ProjError
from sa_crs.plane import check_extent, raster_parameters, to_geo
from sa_spec import zh
from sa_spec.models import BandQuery, DetailedIssue, File, Issue, Json, NdviQuery, Reply

from sa_data import sample_raster
from sa_data.bands import band_report, check_layers, open_scene, overview_notices, samples
from sa_data.ndvi_review import verify_index
from sa_data.pixel_table import NDVI as COUNTS
from sa_data.pixel_table import ndvi_table, pixel_report, rounding_losses
from sa_data.raster_review import write_checked

type Values = NDArray[np.float64]


@dataclass(frozen=True)
class Grid:
    code: int
    extent: list[float]
    dx: float
    dy: float


# OGC GeoTIFF 1.1 §7.4. Projected CRS keys -> EPSG operation parameter codes.
_PROJECTION_KEYS = {3080: "8802", 3081: "8801", 3082: "8806", 3083: "8807", 3092: "8805"}


def _check_parameters(tags: tif.TiffTags, code: int, angular: int, offsets: dict[int, int]) -> None:
    if not offsets:
        return
    if angular != 9102 and (3080 in offsets or 3081 in offsets):
        raise DetailedIssue("grid", zh.RASTER_ANGLE.format(code=code))
    if len(tags.getall(34736) or []) != 1 or tags[34736].dtype != tif.DATATYPE.DOUBLE:
        raise DetailedIssue("grid", zh.RASTER_KEYS)
    values = tags[34736].value
    expected = raster_parameters(code)
    for key, index in offsets.items():
        if not isinstance(values, tuple) or index >= len(values) or not math.isfinite(values[index]):
            raise DetailedIssue("grid", zh.RASTER_KEYS)
        # All grids admitted here use metres. Do not silently prefer a conflicting header.
        reference = 1.0 if key == 3077 else expected[_PROJECTION_KEYS[key]]
        if values[index] != reference:
            raise DetailedIssue(
                "grid", zh.RASTER_PARAMETER_CONFLICT.format(field=zh.RASTER_PARAMETERS[key], code=code)
            )


def grid(page: tif.TiffPage) -> Grid:
    w, h = page.imagewidth, page.imagelength
    if min(w, h, page.samplesperpixel) < 1:
        raise DetailedIssue("grid", zh.RASTER_SCALE)
    tags = page.tags
    for field in (274, 33550, 33922, 34735):
        if tags.get(field, index=1) is not None:
            raise DetailedIssue("grid", zh.RASTER_DUPLICATE.format(field=zh.RASTER_GRID_FIELDS[field]))
    if 34264 in tags or (274 in tags and tags[274].value != 1):
        raise DetailedIssue("grid", zh.RASTER_ORIENTATION)
    if any(k not in tags for k in (33550, 33922, 34735)):
        raise DetailedIssue("grid", zh.RASTER_POSITION_MISSING)
    keys = tags[34735].value
    if (
        tags[34735].dtype != tif.DATATYPE.SHORT
        or not isinstance(keys, tuple)
        or len(keys) < 4
        or keys[:3] not in ((1, 1, 0), (1, 1, 1))
        or len(keys) != 4 + 4 * keys[3]
    ):
        raise DetailedIssue("grid", zh.RASTER_KEYS)
    offsets: dict[int, int] = {}
    codes = {}
    for i in range(4, len(keys), 4):
        key, location, count, value = keys[i : i + 4]
        if key in _PROJECTION_KEYS or key == 3077:
            if key in offsets or location != 34736 or count != 1:
                raise DetailedIssue("grid", zh.RASTER_KEYS)
            offsets[key] = value
        elif key in (1024, 1025, 2048, 2054, 3072, 3076):
            if key in codes or location or count != 1:
                raise DetailedIssue("grid", zh.RASTER_KEYS)
            codes[key] = value
    code = codes.get(3072, 0)
    if not code:
        raise DetailedIssue("grid", zh.RASTER_KEYS)
    try:
        base = to_geo(code)
    except Issue as exc:
        raise DetailedIssue("grid", zh.RASTER_PROJECTION.format(code=code)) from exc
    if code in (4326, 4490, 3857):
        raise DetailedIssue("grid", zh.RASTER_PROJECTION.format(code=code))
    if 2048 in codes and codes[2048] != base:
        raise DetailedIssue("grid", zh.RASTER_BASE.format(code=code, base=base, declared=codes[2048]))
    if codes.get(1024) != 1 or codes.get(1025, 1) != 1 or codes.get(3076, 9001) != 9001:
        raise DetailedIssue("grid", zh.RASTER_MODEL)
    _check_parameters(tags, code, codes.get(2054, 9102), offsets)
    scale = tags[33550].value
    tie = tags[33922].value
    if len(scale) != 3 or len(tie) != 6 or not all(math.isfinite(v) for v in (*scale, *tie)):
        raise DetailedIssue("grid", zh.RASTER_TIE)
    dx, dy = scale[:2]
    if dx <= 0 or dy <= 0 or not 1e-10 <= dx * dy <= 1e10:
        raise DetailedIssue("grid", zh.RASTER_SCALE)
    west, north = tie[3] - dx * tie[0], tie[4] + dy * tie[1]
    bounds = [west, north - h * dy, west + w * dx, north]
    try:
        check_extent(code, tuple(bounds), raster=True)
    except DetailedIssue:
        raise
    except (Issue, ProjError) as exc:
        detail = zh.RASTER_REGISTRY if isinstance(exc, Issue) and str(exc) == "grid" else zh.RASTER_AREA
        raise DetailedIssue("grid", detail.format(code=code)) from exc
    return Grid(code, bounds, dx, dy)


@dataclass(frozen=True)
class Calibration:
    # Compare the declarations before cancelling a shared offset. Only the
    # computation record goes into replies, project history and exported TIFFs.
    declared: dict[str, Decimal]
    record: Json


def calibration(page: tif.TiffPage, index: int, *, pair: bool = False) -> Calibration:
    attrs: dict[str, str] = {}
    if 42112 in page.tags:
        for item in ET.fromstring(page.tags[42112].value).findall("Item"):
            if int(item.get("sample", "-1")) != index - 1:
                continue
            key = item.get("role", item.get("name", "")).lower()
            if key in ("scale", "offset", "unittype") or (pair and key == "description"):
                value = item.text or ""
                if key in ("scale", "offset"):
                    value = value.strip()
                else:
                    # GDAL's XML reader ignores leading XML whitespace, not trailing unit text.
                    value = value.lstrip(" \t\n\r")
                if key in attrs and attrs[key] != value:
                    raise Issue("calibration")
                attrs[key] = value
    raw = {"scale": attrs.get("scale", "1"), "offset": attrs.get("offset", "0")}
    # Python also accepts digit separators and non-ASCII digits. A TIFF
    # calibration field must be readable without those Python conventions.
    if any(not text.isascii() or "_" in text for text in raw.values()):
        raise DetailedIssue("calibration", zh.CALIBRATION_NUMBER.format(band=index))
    try:
        scale, offset = float(raw["scale"]), float(raw["offset"])
        declared = {key: Decimal(value) for key, value in raw.items()}
    except (ValueError, ArithmeticError) as exc:
        raise Issue("calibration") from exc
    for key, converted in (("scale", scale), ("offset", offset)):
        if converted == 0 and not declared[key].is_zero():
            raise DetailedIssue("calibration", zh.CALIBRATION_ZERO[key].format(band=index))
    if not scale or not math.isfinite(scale) or not math.isfinite(offset):
        raise Issue("calibration")
    return Calibration(
        declared,
        {
            "band": index,
            "scale": scale,
            "offset": offset,
            "unit": attrs.get("unittype") or None,
            **(
                {
                    "description": attrs.get("description", ""),
                    "scaleSource": "file" if "scale" in attrs else "default",
                    "offsetSource": "file" if "offset" in attrs else "default",
                }
                if pair
                else {}
            ),
            "defaulted": not {"scale", "offset"}.issubset(attrs),
        },
    )


def index_calibration(page: tif.TiffPage, red: int, nir: int) -> tuple[Json, Json]:
    a, b = calibration(page, red).record, calibration(page, nir).record
    if a["unit"] != b["unit"]:
        raise Issue("calibration")
    return a, b


def _window(red: Values, nir: Values, a: Json, b: Json) -> tuple[Values, NDArray[np.int64]]:
    # The six disjoint classes and signal-relative tolerance are from the archived NDVI algorithm.
    flags = (~np.isfinite(red)).astype(np.uint8)
    flags[~np.isfinite(nir)] |= 2
    counts = np.bincount(flags.ravel(), minlength=6)
    usable = flags == 0
    pixels = np.full(red.shape, np.nan, dtype=np.float64)
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            r = red[usable] * a["scale"] + a["offset"]
            n = nir[usable] * b["scale"] + b["offset"]
            denominator = r + n
            magnitude = np.maximum(
                np.maximum(np.abs(r), np.abs(n)), max(abs(a["offset"]), abs(b["offset"]))
            )
            safe = np.abs(denominator) > 4 * np.finfo("float64").eps * magnitude
            counts[4] = np.count_nonzero(denominator == 0)
            counts[5] = np.count_nonzero(~safe) - counts[4]
            counts[0] = np.count_nonzero(safe)
            valid = (n[safe] - r[safe]) / denominator[safe]
            values = np.full(denominator.shape, np.nan)
            values[safe] = valid
            pixels[usable] = values
        return pixels, counts.astype(np.int64, copy=False)
    except (OverflowError, FloatingPointError) as exc:
        raise Issue("ndvi_overflow") from exc


def calculate(
    red: Values, nir: Values, a: Json, b: Json, step: Callable[[int], None]
) -> tuple[Values, Json]:
    # Reduce over individual finite values, not means of differently sized tiles.
    counts = np.zeros(len(COUNTS), dtype=np.int64)
    pixels = np.empty_like(red)
    stats: Json = {"total": pixels.size, "windows": 0, "outside": 0, "min": math.inf, "max": -math.inf}

    def finite() -> Iterator[float]:
        for y in range(0, red.shape[0], 256):
            for x in range(0, red.shape[1], 256):
                step(2)
                tile = np.s_[y : y + 256, x : x + 256]
                result, partition = _window(red[tile], nir[tile], a, b)
                pixels[tile] = result
                counts[:] += partition
                stats["windows"] += 1
                values = result[np.isfinite(result)]
                if values.size != partition[0]:
                    raise Issue("ndvi_overflow")
                if values.size:
                    stats["min"] = min(stats["min"], float(values.min()))
                    stats["max"] = max(stats["max"], float(values.max()))
                    stats["outside"] += int(np.count_nonzero(np.abs(values) > 1))
                    yield from values.tolist()

    try:
        total = math.fsum(finite())
    except OverflowError as exc:
        raise Issue("ndvi_overflow") from exc
    if not counts[0]:
        raise Issue("ndvi_empty")
    stats.update(zip(COUNTS, counts.tolist(), strict=True))
    stats["mean"] = total / int(counts[0])
    return pixels, stats


def display_sample[T: (np.float64, np.uint8)](
    values: NDArray[T],
) -> tuple[NDArray[T], Json, list[str]]:
    # The map stretches the PNG over the exact source extent. Sample the centre of each
    # displayed cell, as in the band previews, with the existing 1024 pixel display budget.
    height, width = values.shape
    if max(height, width) <= 1024:
        return values, {}, []
    ratio = 1024 / max(height, width)
    w, h = max(1, round(width * ratio)), max(1, round(height * ratio))

    def centres(length: int, size: int) -> NDArray[np.int64]:
        return (2 * np.arange(size, dtype=np.int64) + 1) * length // (2 * size)

    small: NDArray[T] = values[np.ix_(centres(height, h), centres(width, w))]
    info = {"previewGrid": {"width": w, "height": h, "method": "nearest"}}
    return small, info, [zh.RASTER_SAMPLE.format(w=w, h=h, width=width, height=height)]


def preview(small: Values) -> str:
    h, w = small.shape
    rgba = np.empty((h, w, 4), dtype=np.uint8)
    palette = ((36, 101, 157), (174, 204, 215), (245, 231, 187), (130, 183, 109), (15, 99, 73))
    stops = np.linspace(-1, 1, len(palette))
    values = np.nan_to_num(small)
    for i in range(3):
        rgba[:, :, i] = np.interp(values, stops, [c[i] for c in palette])
    rgba[:, :, 3] = np.isfinite(small) * 255

    return png_preview(rgba)


def png_preview(rgba: NDArray[np.uint8]) -> str:
    h, w = rgba.shape[:2]

    def chunk(name: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
    rows = np.empty((h, 1 + 4 * w), dtype=np.uint8)
    rows[:, 0] = 0  # PNG filter type None.
    rows[:, 1:].reshape(h, w, 4)[:] = rgba
    png += chunk(b"IDAT", zlib.compress(memoryview(rows))) + chunk(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(png).decode()


def export(
    values: Values, plane: Grid, a: Json, b: Json, labelled: Json | None = None
) -> tuple[str, int]:
    tags = ET.Element("GDALMetadata")
    ET.SubElement(tags, "Item", name="DESCRIPTION", sample="0", role="description").text = "NDVI"
    for role, band in (("red", a), ("nir", b)):
        for key in ("band", "scale", "offset"):
            ET.SubElement(tags, "Item", name=f"{role}_{key}").text = str(band[key])
    if labelled:
        for name, index in labelled.items():
            ET.SubElement(tags, "Item", name=f"labelled_{name}").text = str(index)
        ET.SubElement(tags, "Item", name="band_selection").text = "user_reviewed"
    ET.SubElement(tags, "Item", name="formula").text = "(nir - red) / (nir + red)"
    ET.SubElement(tags, "Item", name="method").text = "ndvi/1"
    raw, checked = write_checked(geotiff, values, plane, tags, "nan")
    return base64.b64encode(raw).decode(), checked


def geotiff(values: Values | NDArray[np.uint8], plane: Grid, tags: ET.Element, nodata: str) -> bytes:
    raw = BytesIO()
    tif.imwrite(
        raw,
        values,
        metadata=None,
        photometric="minisblack",
        compression="deflate",
        tile=(256, 256),
        extratags=[
            (33550, "d", 3, (plane.dx, plane.dy, 0.0), False),
            (33922, "d", 6, (0.0, 0.0, 0.0, plane.extent[0], plane.extent[3], 0.0), False),
            (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, plane.code), False),
            (42112, "s", 0, ET.tostring(tags), False),
            (42113, "s", 0, nodata, False),
        ],
    )
    return raw.getvalue()


def ndvi(query: NdviQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    step(0)
    with open_scene(files) as (raw, page, mask):
        plane = grid(page)
        step(1)
        selection = BandQuery(
            named_pair=query.named_pair, red_band=query.red_band, nir_band=query.nir_band
        )
        details = band_report(
            selection, page, lambda _: None, mask, allow_partial=True, reviewed=query.reviewed_bands
        )
        chosen = details["selected"]
        if not chosen:
            details.update(sha256=hashlib.sha256(raw).hexdigest(), name=files[0].name)
            return Reply(
                result={"bands": details},
                outcome="unchanged",
                notices=[zh.BAND_STATS, *overview_notices(page)],
            )
        red, nir = chosen["red_band"], chosen["nir_band"]
        a, b = index_calibration(page, red, nir)
        bases = details["bandSources"]
        red_source, nir_source = (zh.BAND_ORIGINS[bases[key]] for key in ("red_band", "nir_band"))
        notices = [
            zh.NDVI_NOTE.format(**chosen, origin=red_source)
            if red_source == nir_source
            else zh.NDVI_MIXED.format(**chosen, red=red_source, nir=nir_source)
        ]
        labelled = details.get("labelledBands")
        if labelled:
            notices.append(zh.NDVI_REVIEWED.format(**labelled, red=red, nir=nir))
        if query.named_pair:
            notices.append(zh.NDVI_CODES)
        if a["defaulted"] or b["defaulted"]:
            notices.append(zh.NDVI_DEFAULT)
        if not a["unit"]:
            notices.append(zh.NDVI_UNIT)
        notices.extend(overview_notices(page))
        step(2)
        check_layers(page.imagewidth, page.imagelength, change=False)
        shape = (page.imagelength, page.imagewidth)
        # Only the small four-plane example grid needs two extra planes.
        reference = sample_raster.INDEX.get(shape) if page.samplesperpixel == 4 else None
        chosen_layers = (1, 2, 3, 4) if reference else (red, nir)
        layers = {i: np.full(shape, np.nan) for i in chosen_layers}
        for index, y, x, block in samples(page, mask, bands=chosen_layers):
            h, w = block.shape
            layers[index + 1][y : y + h, x : x + w] = block
        example = reference is not None and all(
            sample_raster.plane_digest(layers[i]) == expected for i, expected in enumerate(reference, 1)
        )
        if example:
            if (red, nir) != (3, 4):
                raise Issue("ndvi_example_bands")
            notices.append(zh.NDVI_EXAMPLE)
        layers[red].setflags(write=False)
        layers[nir].setflags(write=False)
        pixels, stats = calculate(layers[red], layers[nir], a.copy(), b.copy(), step)
        verify_index(layers[red], layers[nir], a, b, pixels, stats, step)
        layers.clear()
        payload, checked = export(pixels, plane, a, b, labelled)
        validity = ndvi_table(stats, page.imagewidth * page.imagelength, plane.dx * plane.dy)
        if stats["outside"]:
            notices.append(zh.NDVI_OUTSIDE.format(count=stats["outside"]))
        small, display, losses = display_sample(pixels)
        losses.extend(rounding_losses(validity, plane.dx * plane.dy))
        if display and not np.isfinite(small).any():
            display["previewWarning"] = "empty"
            losses.append(zh.RASTER_SAMPLE_EMPTY)
        return Reply(
            outcome="changed",
            result={
                "analysis": "ndvi",
                **({"sampleScenes": {"image": "ndvi"}, "demo": True} if example else {}),
                **({"labelledBands": labelled} if labelled else {}),
                "query": {
                    "title": query.title,
                    **({"reviewed_bands": True} if query.reviewed_bands else {}),
                    **({"named_pair": True} if query.named_pair else {}),
                    **chosen,
                },
                "stats": stats,
                "validity": validity,
                "pixelReport": pixel_report(stats, validity),
                "count": stats["valid"],
                "crs": plane.code,
                "extent": plane.extent,
                "pixelArea": plane.dx * plane.dy,
                "calibration": {"red": a, "nir": b},
                "origin": details["origin"],
                "bandSources": bases,
                "width": page.imagewidth,
                "height": page.imagelength,
                "mode": "explore",
                **display,
                "preview": preview(small),
                "geotiff": payload,
                "readback": {"grids": 1, "pixels": pixels.size, "tiles": checked},
            },
            notices=notices,
            losses=[zh.NDVI_PREVIEW, *losses],
        )
