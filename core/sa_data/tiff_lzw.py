"""TIFF 6.0 §§13–15. Byte-aligned samples, per-strip or per-tile LZW."""

from collections.abc import Iterator
from typing import Any

import numpy as np
import tifffile as tif
from numpy.typing import NDArray
from sa_spec.models import Issue

CLEAR = 256
END = 257
BASE = tuple(bytes([c]) for c in range(256)) + (b"", b"")


def expand(raw: bytes, expected: int) -> bytearray:
    """Decode exactly one block. Never write beyond the declared grid."""
    if expected <= 0 or not raw:
        raise Issue("raster")
    table = list(BASE)
    output = bytearray()
    previous = b""
    bits = 0
    available = 0
    width = 9
    initialized = False
    for byte in raw:
        bits = (bits << 8) | byte
        available += 8
        if available < width:
            continue
        available -= width
        code = bits >> available
        bits &= (1 << available) - 1
        if code == CLEAR:
            del table[len(BASE) :]
            previous = b""
            width = 9
            initialized = True
            continue
        if not initialized:
            raise Issue("raster")
        if code == END:
            if len(output) != expected:
                raise Issue("raster")
            return output
        if code < len(table):
            word = table[code]
        elif previous and code == len(table):
            word = previous + previous[:1]
        else:
            raise Issue("raster")
        if len(output) + len(word) > expected:
            raise Issue("raster")
        output.extend(word)
        if previous:
            if len(table) >= 4096:
                raise Issue("raster")
            table.append(previous + word[:1])
            # TIFF changes width after inserting entries 510, 1022 and 2046.
            if len(table) in (511, 1023, 2047):
                width += 1
        previous = word
    raise Issue("raster")


def blocks(
    page: tif.TiffPage, limit: int
) -> Iterator[tuple[NDArray[Any], tuple[int, ...], tuple[int, ...]]]:
    if (
        page.dtype is None
        or page.dtype.kind not in "iuf"
        or page.bitspersample != page.dtype.itemsize * 8
        or page.fillorder != 1
        or page.predictor not in (1, 2)
        or page.imagedepth != 1
        or page.predictor == 2
        and page.dtype.kind == "f"
    ):
        raise Issue("raster")
    dtype = page.dtype.newbyteorder(page.parent.byteorder)
    cols = page.tilewidth if page.is_tiled else page.imagewidth
    rows = page.tilelength if page.is_tiled else page.rowsperstrip
    planes = page.samplesperpixel if page.planarconfig == 2 else 1
    channels = page.samplesperpixel // planes
    if min(cols, rows, channels) <= 0:
        raise Issue("raster")
    across = (page.imagewidth + cols - 1) // cols
    down = (page.imagelength + rows - 1) // rows
    count = across * down * planes
    if len(page.dataoffsets) != count or len(page.databytecounts) != count:
        raise Issue("raster")
    stream = page.parent.filehandle
    for idx, (offset, size) in enumerate(zip(page.dataoffsets, page.databytecounts, strict=True)):
        plane, within = divmod(idx, across * down)
        row, col = divmod(within, across)
        y, x = row * rows, col * cols
        height = rows if page.is_tiled else min(page.imagelength - y, rows)
        expected = height * cols * channels * dtype.itemsize
        if expected > limit:
            raise Issue("raster_block")
        if offset <= 0 or size <= 0 or offset + size > stream.size:
            raise Issue("raster")
        stream.seek(offset)
        compressed = stream.read(size)
        if len(compressed) != size:
            raise Issue("raster")
        source = expand(compressed, expected)
        shape = (1, height, cols, channels)
        data = np.frombuffer(source, dtype=dtype).reshape(shape)
        if page.predictor == 2:
            # Integer differencing wraps in the original sample width, separately per row and band.
            np.add.accumulate(data, axis=2, dtype=page.dtype, out=data)
        yield data, (plane, 0, y, x, 0), shape
