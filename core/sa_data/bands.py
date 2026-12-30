"""Identify red and NIR from an in-memory, single-image multisample TIFF."""

import html
import math
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from io import BytesIO
from struct import error as StructError
from xml.etree import ElementTree as ET

import numpy as np
import tifffile as tif
from numpy.typing import NDArray
from sa_spec import zh
from sa_spec.models import BandQuery, DetailedIssue, File, Issue, Json

from sa_data import band_labels, memory, tiff_lzw
from sa_data.band_preview import BandPreview
from sa_data.encoded import binary
from sa_data.mask import Mask

# The block limit is from the archived GeoTIFF input checker, not a radiometric threshold.
MAX_BLOCK = 64 * 1024**2


def metadata(page: tif.TiffPage, named: bool) -> band_labels.BandMapping:
    names: list[list[str]] = [[] for _ in range(page.samplesperpixel)]
    tags: dict[str, str] = {}
    eo = None
    if 42112 in page.tags:
        xml = page.tags[42112].value
        if not isinstance(xml, str) or "<!" in xml or page.tags.get(42112, index=1) is not None:
            raise Issue("raster")
        root = ET.fromstring(xml)
        if root.tag != "GDALMetadata":
            raise Issue("raster")
        for tag in root.findall("Item"):
            key = tag.attrib["name"].casefold()
            value = tag.text or ""
            # GDAL writes the quotes of embedded JSON as escaped entities inside XML.
            if "&quot;" in value and key in {"eo", "eo:bands", "bands"}:
                value = html.unescape(value)
            if "sample" in tag.attrib:
                index = int(tag.attrib["sample"])
                if not 0 <= index < len(names):
                    raise Issue("raster")
                if key in band_labels.TAG_NAMES or tag.get("role") == "description":
                    names[index].append(value)
            elif tag.get("domain") == "eo" and key == "bands":
                if eo is not None and eo != value:
                    raise Issue("raster")
                eo = value
            elif key in {"platform", "eo:bands", "eo"}:
                if key in tags and tags[key] != value:
                    raise Issue("raster")
                tags[key] = value
    return band_labels.resolve(names, tags, eo, named_pair=named)


def require_raster_memory(size: int) -> None:
    try:
        if size > memory.available():
            raise Issue("raster_memory")
    except OSError as exc:
        raise Issue("raster_memory") from exc


def check_block(page: tif.TiffPage) -> None:
    if page.dtype is None:
        raise Issue("raster")
    # TIFF strips stop at the last row, edge tiles occupy their whole rectangle.
    w = page.tilewidth if page.is_tiled else page.imagewidth
    h = page.tilelength if page.is_tiled else min(page.rowsperstrip, page.imagelength)
    channels = 1 if page.planarconfig == 2 else page.samplesperpixel
    if w * h * channels * page.dtype.itemsize > MAX_BLOCK:
        raise Issue("raster_block")


def check_layers(width: int, height: int, *, change: bool) -> None:
    # Both calculations retain two Float64 inputs. NDVI adds a Float64 grid,
    # change reuses the second input and allocates a byte classification grid.
    cells = width * height
    number = np.dtype(np.float64).itemsize
    category = np.dtype(np.uint8).itemsize
    layers = cells * (2 * number + (category if change else number))
    # Estimate the disk image before compression, including edge-tile padding.
    # Returned data include the TIFF (or ZIP), Base64 bytes and their ASCII string.
    padded = ((width + 255) // 256) * ((height + 255) // 256) * 256**2
    size = padded * (number + (category if change else 0))
    encoded = 4 * ((size + 2) // 3)
    output = cells * (number + (category if change else 0)) + size + 2 * encoded
    if change:
        output += padded * number
    require_raster_memory(max(layers, output))


class IntegerPrecisionLoss(DetailedIssue):
    def __init__(self, band: int):
        super().__init__("raster", zh.RASTER_INTEGER.format(band=band))
        self.band = band


def _check_integers(
    cells: NDArray[np.int64 | np.uint64],
    keep: NDArray[np.bool_],
    values: NDArray[np.float64],
    band: int,
) -> None:
    # Two distinct 64-bit samples may round to the same Float64 before subtraction.
    # Compare in the original integer type, in windows to bound temporary copies.
    stop = float(np.iinfo(cells.dtype).max + 1)
    for y in range(0, cells.shape[0], 256):
        for x in range(0, cells.shape[1], 256):
            window = np.s_[y : y + 256, x : x + 256]
            visible = keep[window]
            converted = values[window][visible]
            if np.any(converted >= stop) or not np.array_equal(
                converted.astype(cells.dtype), cells[window][visible]
            ):
                raise IntegerPrecisionLoss(band)


def samples(
    page: tif.TiffPage, mask: tif.TiffPage | None, *, bands: tuple[int, ...] | None = None
) -> Iterator[tuple[int, int, int, NDArray[np.float64]]]:
    valid_mask = None
    if mask is not None:
        if mask.shape != (page.imagelength, page.imagewidth) or mask.dtype != np.dtype(bool):
            raise Issue("raster")
        chunk = math.prod(mask.chunks)
        if chunk > MAX_BLOCK:
            raise Issue("raster_block")
        require_raster_memory(math.prod(page.chunks[:2]) + chunk)
        valid_mask = Mask(mask)
    missing = page.nodata if 42113 in page.tags else None
    segments = tiff_lzw.blocks(page, MAX_BLOCK) if page.compression == 5 else page.segments(maxworkers=1)
    for data, position, _ in segments:
        if data is None:
            raise Issue("raster")
        sample, _, y, x, _ = position
        block = data[0, : page.imagelength - y, : page.imagewidth - x, :]
        visible = valid_mask.window(y, x, block.shape[0], block.shape[1]) if valid_mask else None
        # Decode and check every segment and mask, but only convert requested
        # (one-based) bands. Inspection still visits all bands by default.
        for offset in range(block.shape[-1]):
            if bands is not None and sample + offset + 1 not in bands:
                continue
            cells = block[:, :, offset]
            keep = np.isfinite(cells)
            if visible is not None:
                keep &= visible
            if missing is not None:
                keep &= cells != missing
            values = np.where(keep, cells, np.nan).astype(np.float64, copy=False)
            if cells.dtype.kind in "iu" and cells.dtype.itemsize == 8:
                _check_integers(cells, keep, values, sample + offset + 1)
            yield sample + offset, y, x, values


def statistics(
    page: tif.TiffPage, mask: tif.TiffPage | None, preview: BandPreview | None = None
) -> list[Json]:
    stats: list[Json] = [
        {"valid": 0, "min": None, "max": None, "mean": None} for _ in range(page.samplesperpixel)
    ]
    sums = [0.0] * page.samplesperpixel
    for index, y, x, cells in samples(page, mask):
        if preview is not None:
            preview.add(index, y, x, cells)
        values = cells[np.isfinite(cells)]
        n = int(values.size)
        if not n:
            continue
        row = stats[index]
        low, high = float(values.min()), float(values.max())
        total = n + row["valid"]
        with np.errstate(over="ignore", invalid="ignore"):
            sums[index] += float(values.sum(dtype=np.float64))
        combined = sums[index] / total
        if not math.isfinite(combined):
            raise Issue("raster")
        row.update(
            valid=total,
            mean=combined,
            min=min(low, row["min"]) if row["valid"] else low,
            max=max(high, row["max"]) if row["valid"] else high,
        )
    return stats


def band_report(
    q: BandQuery,
    page: tif.TiffPage,
    step: Callable[[int], None],
    mask: tif.TiffPage | None,
    *,
    inspection: bool = False,
    allow_partial: bool = False,
    reviewed: bool = False,
) -> Json:
    if (
        page.axes not in (("SYX", "YXS", "YX") if inspection else ("SYX", "YXS"))
        or page.samplesperpixel < (1 if inspection else 2)
        or page.dtype is None
        or page.dtype.kind not in "uif"
    ):
        raise Issue("raster")
    check_block(page)
    step(1)
    info = metadata(page, q.named_pair)
    selected = info.suggested
    labelled: dict[str, int] | None = None
    if reviewed and (q.red_band is None or q.nir_band is None or q.named_pair):
        raise Issue("params")
    origin = None
    if selected:
        origin = "wavelength" if any(i in info.centers_um for i in selected.values()) else "labels"
    if (q.red_band is None) != (q.nir_band is None):
        if not allow_partial:
            raise Issue("params")
        role = "nir_band" if q.red_band is None else "red_band"
        supplied = q.red_band or q.nir_band
        if supplied is None or supplied > page.samplesperpixel:
            raise Issue("band_range")
        if (
            (info.reason and not info.missing)
            or supplied in info.other
            or any((key == role) != (value == supplied) for key, value in info.known.items())
        ):
            raise Issue("band_disagreement")
    elif q.red_band is not None and q.nir_band is not None:
        if q.red_band == q.nir_band:
            raise Issue("band_same")
        if max(q.red_band, q.nir_band) > page.samplesperpixel:
            raise Issue("band_range")
        if warning := band_labels.mismatch(selected, q.red_band, q.nir_band):
            # Only a fully identified pair may be explicitly reversed.
            if not reviewed or set(selected.values()) != {q.red_band, q.nir_band}:
                raise DetailedIssue("band_disagreement", warning)
            labelled = dict(selected)
        if info.reason and not info.missing:
            raise Issue("band_disagreement")
        selected = {"red_band": q.red_band, "nir_band": q.nir_band}
        if (
            not labelled and any(selected[role] != i for role, i in info.known.items())
        ) or info.other.intersection(selected.values()):
            raise Issue("band_disagreement")
        origin = "user"
    preview = (
        BandPreview(page.imagewidth, page.imagelength, page.samplesperpixel)
        if info.missing and not selected and page.samplesperpixel > 1
        else None
    )
    stats = statistics(page, mask, preview) if inspection or not selected else None
    step(2)
    layers = [
        {
            "index": i,
            **({"preview": preview.render(i - 1, stats[i - 1])} if preview and stats else {}),
            "names": names,
            "centerUm": str(info.centers_um[i]) if i in info.centers_um else None,
            "stats": stats[i - 1] if stats else None,
        }
        for i, names in enumerate(info.names, 1)
    ]
    return {
        **({"labelledBands": labelled} if labelled else {}),
        "namedPair": q.named_pair,
        "canChoose": page.samplesperpixel > 1 and info.missing and not selected,
        "selected": selected,
        "origin": origin,
        "bandSources": {
            key: "user"
            if getattr(q, key) is not None
            else "wavelength"
            if index in info.centers_um
            else "labels"
            for key, index in selected.items()
        },
        "layers": layers,
        "reason": info.reason if not selected else "",
        "width": page.imagewidth,
        "height": page.imagelength,
        "method": band_labels.REVIEW_METHOD,
    }


def _full_resolution(tiff: tif.TiffFile) -> tuple[tif.TiffPage, tif.TiffPage | None]:
    base = tiff.pages[0]
    if not isinstance(base, tif.TiffPage) or base.subfiletype or base.subifds:
        raise Issue("raster")
    mask = None
    images: set[tuple[int, int]] = set()
    masks: set[tuple[int, int]] = set()
    full = (base.imagelength, base.imagewidth)
    for page in tiff.pages:
        if page.index == 0:
            continue
        if not isinstance(page, tif.TiffPage) or page.subifds:
            raise Issue("raster")
        kind = int(page.subfiletype)
        shape = (page.imagelength, page.imagewidth)
        if kind in (4, 5):
            if page.dtype != np.dtype(bool) or page.shape != shape:
                raise Issue("raster")
            if kind == 4:
                if shape != full or mask is not None:
                    raise Issue("raster")
                mask = page
                continue
            sizes = masks
        elif kind == 1 and page.samplesperpixel == base.samplesperpixel and page.dtype == base.dtype:
            sizes = images
        else:
            raise Issue("raster")
        h, w = shape
        if not 0 < h <= full[0] or not 0 < w <= full[1] or shape == full or shape in sizes:
            raise Issue("raster")
        sizes.add(shape)
    if masks and (mask is None or not masks <= images):
        raise Issue("raster")
    return base, mask


def overview_notices(page: tif.TiffPage) -> list[str]:
    return (
        [zh.OVERVIEW_ONLY]
        if any(isinstance(p, tif.TiffPage) and p.is_reduced for p in page.parent.pages)
        else []
    )


def _valid_nodata(page: tif.TiffPage) -> bool:
    # The TIFF reader can log a warning and keep its default zero when parsing
    # fails. Check the actual declaration before treating any zero as missing.
    tag = page.tags.get(42113)
    if tag is None:
        return True
    text = tag.value
    if (
        page.tags.get(42113, index=1) is not None
        or tag.dtype != tif.DATATYPE.ASCII
        or not isinstance(text, str)
        or not text.isascii()
        or "_" in text
        or page.dtype is None
    ):
        return False
    kind = page.dtype.kind
    try:
        if kind in "iu":
            number = int(text)
            limits = np.iinfo(page.dtype)
            return bool(limits.min <= number <= limits.max and page.nodata == number)
        if kind == "f":
            value = float(text)
            raw = Decimal(text)
            if math.isnan(value):
                return math.isnan(page.nodata)
            if not raw.is_finite():
                return bool(page.nodata == value)
            with np.errstate(over="ignore", under="ignore"):
                converted = page.dtype.type(value)
            return bool(
                math.isfinite(converted) and (converted != 0 or raw.is_zero()) and page.nodata == value
            )
    except (ArithmeticError, ValueError, TypeError):
        return False
    return False


@contextmanager
def open_scene(files: list[File]) -> Iterator[tuple[bytes, tif.TiffPage, tif.TiffPage | None]]:
    if len(files) != 1 or not files[0].name.lower().endswith((".tif", ".tiff")):
        raise Issue("raster")
    try:
        raw = binary(files[0].content)
        with BytesIO(raw) as stream, tif.TiffFile(stream, _multifile=False) as tiff:
            page, mask = _full_resolution(tiff)
            # Unsupported types are rejected by the command's storage check.
            # They have no real-valued nodata interpretation to validate here.
            if page.dtype is not None and page.dtype.kind in "iuf" and not _valid_nodata(page):
                raise DetailedIssue("raster", zh.RASTER_NODATA.format(name=files[0].name))
            yield raw, page, mask
    except Issue:
        raise
    except (
        ArithmeticError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        ET.ParseError,
        RuntimeError,
        OSError,
        StructError,
        AttributeError,
    ) as exc:
        raise Issue("raster") from exc
