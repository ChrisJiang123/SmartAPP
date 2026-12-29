"""Reference B masks, measured zeros, and a whole missing first window."""

import base64
import io

import numpy as np
import tifffile
from sa_tools.registry import execute
from test_ndvi import scene


def read_index(source):
    reply = execute("rs.ndvi", {}, [source])
    assert reply.outcome == "changed"
    result = reply.result
    assert result["stats"]["windows"] == 6
    assert result["stats"]["total"] == 257 * 513
    with tifffile.TiffFile(io.BytesIO(base64.b64decode(result["geotiff"]))) as f:
        assert np.isnan(f.pages[0].nodata)
        return result, f.pages[0].asarray()


def integer_calibration():
    y, x = np.indices((257, 513))
    r = ((x * 3 + y * 17) % 101 + 3).astype("int16")
    n = ((x * 11 + y * 23) % 235 + 2).astype("int16")
    r[:256, :256] = -99
    n[::31, ::13] = -99
    r[-1, -1], n[-1, -1] = 3, 2
    return r, n


def test_K18_03_RS_F02_integer_reference_missing_first_window():
    red, nir = integer_calibration()
    source = scene(red=red, nir=nir, calibration=((0.002, -0.004), (0.003, -0.009)))
    result, values = read_index(source)
    r, n = 3 * red - 9, 2 * nir - 4
    valid = (red != -99) & (nir != -99) & (r + n != 0)
    expected = (n - r)[valid] / (n + r)[valid]
    np.testing.assert_array_equal(np.isfinite(values), valid)
    np.testing.assert_allclose(values[valid], expected, atol=1e-12, rtol=0)
    stats = result["stats"]
    assert stats["valid"] == int(valid.sum()) and stats["unstable"] > 0
    assert abs(stats["mean"] - expected.mean()) <= 1e-12
    assert result["validity"]["nodata"] == np.count_nonzero(~valid)


def test_K18_03_RS_F02_masks_partial_windows_and_measured_zero():
    red = np.ones((257, 513))
    nir = np.full_like(red, 3)
    red[0, 0] = nir[0, 256] = red[256, 256] = nir[256, 256] = -99
    red[256, 0] = np.inf
    nir[1, 512] = np.nan
    red[0, 512] = nir[0, 512] = 0
    nir[255, 256] = -1
    nir[2, 2] = 1
    mask = np.ones_like(red, dtype=bool)
    mask[256, 512] = False
    result, values = read_index(scene(red=red, nir=nir, mask=mask))
    counts = [131833, 2, 2, 2, 2, 0]
    assert [row["pixels"] for row in result["validity"]["rows"]] == counts
    expected = np.full_like(red, 0.5)
    for index in [(0, 0), (256, 0), (0, 256), (1, 512), (256, 256), (0, 512), (255, 256), (256, 512)]:
        expected[index] = np.nan
    expected[2, 2] = 0
    assert result["stats"]["mean"] == np.nanmean(expected)
    np.testing.assert_equal(values, expected)
