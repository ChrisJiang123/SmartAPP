"""Compare a computed NDVI grid against the original band pair before writing it."""

import math
import zlib
from collections.abc import Callable, Iterator
from struct import error as StructError
from typing import IO, NamedTuple

import numpy as np
import tifffile as tif
from numpy.typing import NDArray
from sa_spec.models import Issue, Json

from sa_data.bands import MAX_BLOCK

type Values = NDArray[np.float64]


def verify_index(
    red: Values, nir: Values, a: Json, b: Json, values: Values, stats: Json, step: Callable[[int], None]
) -> None:
    if values.shape != red.shape or values.dtype != np.float64 or not isinstance(stats, dict):
        raise Issue("raster_review")
    height, width = red.shape
    expected: Json = {
        "total": red.size,
        "windows": 0,
        "outside": 0,
        "min": math.inf,
        "max": -math.inf,
        "valid": 0,
        "redInvalid": 0,
        "nirInvalid": 0,
        "bothInvalid": 0,
        "zero": 0,
        "unstable": 0,
    }

    def review() -> Iterator[float]:
        for i in range(0, height, 256):
            for j in range(0, width, 256):
                step(2)
                expected["windows"] += 1
                tile = np.s_[i : i + 256, j : j + 256]
                left, right = red[tile], nir[tile]
                visible_r, visible_n = np.isfinite(left), np.isfinite(right)
                expected["bothInvalid"] += int(np.count_nonzero(~(visible_r | visible_n)))
                expected["redInvalid"] += int(np.count_nonzero(visible_n & ~visible_r))
                expected["nirInvalid"] += int(np.count_nonzero(visible_r & ~visible_n))
                candidate = visible_n & visible_r
                r = left[candidate] * a["scale"] + a["offset"]
                n = right[candidate] * b["scale"] + b["offset"]
                # The same denominator rule as archive B. Keep the independent
                # calculation separate from the analysis window implementation.
                denominator = n + r
                level = np.maximum(np.abs(n), np.abs(r))
                limit = np.maximum(level, max(abs(b["offset"]), abs(a["offset"]))) * (4 * math.ulp(1.0))
                exact = denominator == 0
                valid = np.abs(denominator) > limit
                expected["zero"] += int(np.count_nonzero(exact))
                expected["unstable"] += int(np.count_nonzero(~(valid | exact)))
                ratio = (n[valid] - r[valid]) / denominator[valid]
                presented = values[tile]
                mask = candidate.copy()
                mask[candidate] = valid
                if (
                    not np.isnan(presented[~mask]).all()
                    or not np.array_equal(presented[mask], ratio)
                    or not np.isfinite(ratio).all()
                ):
                    raise Issue("raster_review")
                if ratio.size:
                    expected["valid"] += ratio.size
                    expected["outside"] += int(np.count_nonzero((ratio < -1) | (ratio > 1)))
                    expected["min"] = min(expected["min"], float(ratio.min()))
                    expected["max"] = max(expected["max"], float(ratio.max()))
                    yield from ratio.tolist()

    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            total = math.fsum(review())
            expected["mean"] = total / expected["valid"]
    except ArithmeticError as exc:
        raise Issue("raster_review") from exc
    if stats.keys() != expected.keys() or any(
        type(stats[k]) is not type(v) or stats[k] != v for k, v in expected.items()
    ):
        raise Issue("raster_review")


class IndexGrid(NamedTuple):
    code: int
    extent: list[float]
    area: float
    metadata: str


def _index_grid(page: tif.TiffPage) -> IndexGrid | None:
    # Read just the layout emitted by the original writer. The saved result
    # should not depend on today's list of supported input projections.
    tags = page.tags
    if not any(field in tags for field in (33550, 33922, 34735)):
        return None
    if (
        any(tags.get(field, index=1) is not None for field in (274, 33550, 33922, 34735, 42112))
        or 34264 in tags
        or 330 in tags
        or (274 in tags and tags[274].value != 1)
        or tags[34735].dtype != tif.DATATYPE.SHORT
    ):
        raise Issue("integrity")
    keys = tags[34735].value
    if len(keys) != 16 or keys[:-1] != (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1):
        raise Issue("integrity")
    dx, dy, dz = tags[33550].value
    i, j, k, west, north, z = tags[33922].value
    if (
        (i, j, k, z, dz) != (0, 0, 0, 0, 0)
        or dx <= 0
        or dy <= 0
        or not all(math.isfinite(v) for v in (west, north, dx, dy))
    ):
        raise Issue("integrity")
    extent = [west, north - page.imagelength * dy, west + page.imagewidth * dx, north]
    metadata = tags[42112].value
    if not isinstance(metadata, str):
        raise Issue("integrity")
    return IndexGrid(keys[-1], extent, dx * dy, metadata)


def verify_saved_index(stream: IO[bytes], width: int, height: int, stats: Json) -> IndexGrid | None:
    """Read only the original Float64 output tiles, ignoring their edge padding."""
    measured: Json = {"windows": 0, "valid": 0, "outside": 0, "min": math.inf, "max": -math.inf}
    columns = (width + 255) // 256
    count = columns * ((height + 255) // 256)

    def finite(page: tif.TiffPage) -> Iterator[float]:
        for number, (data, position, _) in enumerate(page.segments(maxworkers=1)):
            row, column = divmod(number, columns)
            y, x = row * 256, column * 256
            if (
                data is None
                or data.shape != (1, 256, 256, 1)
                or position != (0, 0, y, x, 0)
                or number >= count
            ):
                raise Issue("integrity")
            measured["windows"] += 1
            tile = data[0, : height - y, : width - x, 0]
            if np.isinf(tile).any():
                raise Issue("integrity")
            values = tile[~np.isnan(tile)]
            if values.size:
                measured["valid"] += values.size
                measured["outside"] += int(np.count_nonzero(np.abs(values) > 1))
                measured["min"] = min(measured["min"], float(values.min()))
                measured["max"] = max(measured["max"], float(values.max()))
                yield from values.tolist()

    try:
        with tif.TiffFile(stream, _multifile=False) as file:
            page = file.pages[0]
            if (
                len(file.pages) != 1
                or not isinstance(page, tif.TiffPage)
                or page.shape != (height, width)
                or page.dtype != np.float64
                or page.samplesperpixel != 1
                or not page.is_tiled
                or (page.tilelength, page.tilewidth) != (256, 256)
                or page.compression not in (8, 32946)
                or 42113 not in page.tags
                or not math.isnan(page.nodata)
                or len(page.databytecounts) != count
                or any(not 0 < size <= MAX_BLOCK for size in page.databytecounts)
            ):
                raise Issue("integrity")
            # A decoder can return all samples even if a trailing checksum
            # is missing. Check complete, non-overlapping stored tile spans.
            end = 0
            for offset, size in zip(page.dataoffsets, page.databytecounts, strict=True):
                if offset < end or offset + size > file.filehandle.size:
                    raise Issue("integrity")
                end = offset + size
            grid = _index_grid(page)
            # The original reduction sums cells in tile order, then divides once.
            measured["mean"] = math.fsum(finite(page)) / measured["valid"]
    except (
        ArithmeticError,
        ValueError,
        OSError,
        TypeError,
        LookupError,
        RuntimeError,
        StructError,
        EOFError,
        zlib.error,
    ) as exc:
        raise Issue("integrity") from exc
    if measured["windows"] != count or any(stats.get(k) != v for k, v in measured.items()):
        raise Issue("integrity")
    return grid
