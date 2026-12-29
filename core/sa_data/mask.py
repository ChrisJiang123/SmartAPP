"""Read the bit mask for one image window even if its tiles use a different grid."""

import numpy as np
import tifffile as tif
from numpy.typing import NDArray
from sa_spec.models import Issue


class Mask:
    def __init__(self, page: tif.TiffPage):
        self.page = page
        self.rows, self.cols = page.chunks
        self.cache: tuple[int, NDArray[np.bool_]] | None = None
        if min(self.rows, self.cols) <= 0:
            raise Issue("raster")
        self.across = (page.imagewidth + self.cols - 1) // self.cols
        count = self.across * ((page.imagelength + self.rows - 1) // self.rows)
        if len(page.dataoffsets) != count or len(page.databytecounts) != count:
            raise Issue("raster")

    def _tile(self, row: int, col: int) -> NDArray[np.bool_]:
        index = row * self.across + col
        if self.cache and self.cache[0] == index:
            return self.cache[1]
        self.cache = None
        page = self.page
        origin = (0, 0, row * self.rows, col * self.cols, 0)
        offset = page.dataoffsets[index]
        size = page.databytecounts[index]
        source = page.parent.filehandle
        if min(offset, size) <= 0 or offset + size > source.size:
            raise Issue("raster")
        # The image iterator and mask share the same file handle.
        previous = source.tell()
        try:
            source.seek(offset)
            encoded = source.read(size)
        finally:
            source.seek(previous)
        if len(encoded) != size:
            raise Issue("raster")
        data, position, _ = page.decode(encoded, index)
        height = self.rows if page.is_tiled else min(self.rows, page.imagelength - origin[2])
        if (
            data is None
            or data.dtype != np.dtype(bool)
            or position != origin
            or data.shape != (1, height, self.cols, 1)
        ):
            raise Issue("raster")
        tile: NDArray[np.bool_] = data[0, :, :, 0]
        self.cache = index, tile
        return tile

    def window(self, y: int, x: int, h: int, w: int) -> NDArray[np.bool_]:
        if (
            min(y, x) < 0
            or min(h, w) <= 0
            or y + h > self.page.imagelength
            or x + w > self.page.imagewidth
        ):
            raise Issue("raster")
        out = np.empty((h, w), dtype=np.bool_)
        for row in range(y // self.rows, (y + h - 1) // self.rows + 1):
            top = row * self.rows
            a, b = max(top, y), min(top + self.rows, y + h)
            for col in range(x // self.cols, (x + w - 1) // self.cols + 1):
                left = col * self.cols
                c, d = max(left, x), min(left + self.cols, x + w)
                out[a - y : b - y, c - x : d - x] = self._tile(row, col)[
                    a - top : b - top, c - left : d - left
                ]
        return out
