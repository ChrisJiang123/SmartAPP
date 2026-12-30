"""Use the final pixel of a partial tile or strip, including independently tiled masks."""

import base64
import io

import numpy as np
import pytest
import tifffile as tif
from sa_spec.models import File
from sa_tools.registry import execute
from test_change import Q
from test_integer_raster import images
from test_ndvi import pixels
from test_raster_nodata import raster
from test_zonal import PARAMS, parcels


def multichannel(planar, tiled, *, bad=2, masked=False):
    # Every valid red/NIR pair (2, 6) gives (6 - 2) / (6 + 2) = 0.5.
    layers = np.full((3, 17, 18), 2, dtype="uint64")
    layers[1] = 6
    layers[bad - 1, -1, -1] = 2**56 + 6
    with tif.TiffFile(io.BytesIO(base64.b64decode(raster().content))) as template:
        tags = [template.pages[0].tags[key] for key in (33550, 33922, 34735)]
        geo = [(t.code, t.dtype, t.count, t.value, False) for t in tags]
    buf = io.BytesIO()
    with tif.TiffWriter(buf) as writer:
        writer.write(
            layers if planar == "separate" else np.moveaxis(layers, 0, -1),
            planarconfig=planar,
            photometric="minisblack",
            metadata=None,
            extratags=geo,
            compression="deflate",
            **({"tile": (16, 16)} if tiled else {"rowsperstrip": 8}),
        )
        if masked:
            keep = np.ones((17, 18), dtype=bool)
            keep[-1, -1] = False
            writer.write(keep, subfiletype=4, photometric="mask", metadata=None, rowsperstrip=4)
    return File(name="多层影像.tif", content=base64.b64encode(buf.getvalue()).decode())


@pytest.mark.parametrize("period", [0, 1])
def test_K07_03_RS_D04_K18_03_name_the_period_while_kept_header_checks_remain_explicit(period):
    a, b = images(2**56, 6, "uint64")
    pair = [a, b] if period else [b, a]
    inspected = execute("rs.check_pair", {"band": 1}, pair)
    assert not inspected.error and "未读取像元" in inspected.result["summary"]
    for op, query, inputs in (
        ("rs.change", Q, pair),
        ("rs.zonal", PARAMS, [*pair, parcels([(0, -20, 20, 0)])]),
    ):
        out = execute(op, query, inputs)
        assert out.error == "raster" and not out.result
        notice = out.notices[0]
        assert notice.startswith(("前期影像", "后期影像")[period])
        assert "整数" in notice and "第 1 层" in notice and "精度" in notice
        assert ".tif" not in notice and "定位" not in notice


@pytest.mark.parametrize("planar", ["separate", "contig"])
@pytest.mark.parametrize("tiled", [True, False])
def test_K18_03_RS_D04_use_only_visible_selected_integer_pixels(planar, tiled):
    q = {"red_band": 1, "nir_band": 2}
    blocked = execute("rs.ndvi", q, [multichannel(planar, tiled)])
    assert blocked.error == "raster" and "第 2 层" in blocked.notices[0]
    for layer, masked in ((2, True), (3, False)):
        source = multichannel(planar, tiled, bad=layer, masked=masked)
        ok = execute("rs.ndvi", q, [source])
        assert not ok.error
        assert ok.result["stats"]["valid"] == 17 * 18 - int(masked)
        expected = np.full((17, 18), 0.5)
        if masked:
            expected[-1, -1] = np.nan
        np.testing.assert_equal(pixels(ok.result), expected)
        if layer == 3:
            check = execute("rs.bands", {}, [source])
            assert check.error == "raster" and "第 3 层" in check.notices[0]
