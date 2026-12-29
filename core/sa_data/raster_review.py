"""Verify the serialized GeoTIFF against its source grid and the computed tiles."""

import math
import zlib
from collections.abc import Callable
from copy import deepcopy
from io import BytesIO
from struct import error as StructError
from typing import TYPE_CHECKING
from xml.etree import ElementTree as ET

import numpy as np
import tifffile as tif
from numpy.typing import NDArray
from sa_spec.models import Issue

if TYPE_CHECKING:
    from sa_data.ndvi import Grid


type Raster = NDArray[np.float64] | NDArray[np.uint8]


def write_checked(
    writer: Callable[[Raster, "Grid", ET.Element, str], bytes],
    values: Raster,
    plane: "Grid",
    tags: ET.Element,
    nodata: str,
) -> tuple[bytes, int]:
    # Keep the expected georeferencing and tags independent of mutable writer inputs.
    readonly = values.view()
    readonly.setflags(write=False)
    try:
        raw = writer(readonly, deepcopy(plane), deepcopy(tags), nodata)
    except ValueError as exc:
        raise Issue("raster_review") from exc
    return raw, verify_geotiff(raw, values, plane, tags)


def verify_geotiff(
    raw: bytes, expected: NDArray[np.float64] | NDArray[np.uint8], plane: "Grid", tags: ET.Element
) -> int:
    h, w = expected.shape
    codes = (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, plane.code)
    required = {
        33550: (plane.dx, plane.dy, 0.0),
        33922: (0.0, 0.0, 0.0, plane.extent[0], plane.extent[3], 0.0),
        34735: codes,
        42112: ET.tostring(tags).decode("ascii"),
        42113: "255" if expected.dtype == np.uint8 else "nan",
    }
    try:
        with BytesIO(raw) as stream, tif.TiffFile(stream, _multifile=False) as file:
            if len(file.pages) != 1:
                raise Issue("raster_review")
            page = file.pages[0]
            if (
                not isinstance(page, tif.TiffPage)
                or page.shape != expected.shape
                or page.samplesperpixel != 1
                or page.dtype != expected.dtype
                or not page.is_tiled
                or (page.tilelength, page.tilewidth) != (256, 256)
                or 34264 in page.tags
                or 330 in page.tags
                or (274 in page.tags and page.tags[274].value != 1)
            ):
                raise Issue("raster_review")
            for code, value in required.items():
                if page.tags[code].value != value or page.tags.get(code, index=1) is not None:
                    raise Issue("raster_review")
            if not (page.nodata == 255 if expected.dtype == np.uint8 else math.isnan(page.nodata)):
                raise Issue("raster_review")
            remaining = {(y, x) for y in range(0, h, 256) for x in range(0, w, 256)}
            tiles = len(remaining)
            for data, position, _ in page.segments(maxworkers=1):
                _, _, y, x, _ = position
                if data is None or (y, x) not in remaining:
                    raise Issue("raster_review")
                remaining.remove((y, x))
                block = expected[y : y + 256, x : x + 256]
                actual = data[0, : block.shape[0], : block.shape[1], 0]
                if np.isinf(actual).any() or not np.array_equal(actual, block, equal_nan=True):
                    raise Issue("raster_review")
            if remaining:
                raise Issue("raster_review")
            return tiles
    except Issue:
        raise
    except (
        OSError,
        ValueError,
        OverflowError,
        RuntimeError,
        TypeError,
        LookupError,
        StructError,
        zlib.error,
    ) as exc:
        raise Issue("raster_review") from exc
