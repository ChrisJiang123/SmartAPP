"""Integer changes of six at a threshold of five affect one 10 m by 10 m cell."""

import base64
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import pytest
import tifffile as tif
from sa_data import bands
from sa_spec.models import Issue
from sa_tools.registry import execute
from test_change import Q
from test_raster_nodata import raster
from test_zonal import PARAMS, parcels


def images(n, delta, dtype):
    before = raster(dtype=dtype, values=((n, 0), (18, 1)))
    after = raster(dtype=dtype, values=((n + delta, 0), (18, 1)), name="后期.tif")
    return before, after


@pytest.mark.parametrize(
    ("dtype", "n", "delta"),
    [
        ("uint64", 2**56, 6),
        ("int64", -(2**56), 6),
        ("uint64", 2**64 - 1, -8),
        ("int64", 2**63 - 1, -6),
        ("int64", -(2**63), 1),
        ("uint64", 2**53, 1),
        ("int64", -(2**53), -1),
    ],
)
def test_RS_D04_K18_03_do_not_mark_a_lost_integer_as_stable(dtype, n, delta):
    a, b = images(n, delta, dtype)
    original = (a.content, b.content)
    for command, query, files in (
        ("rs.change", Q, [a, b]),
        ("rs.zonal", PARAMS, [a, b, parcels([(0, -20, 20, 0)])]),
        ("data.check", {}, [b]),
    ):
        reply = execute(command, query, files)
        assert reply.error == "raster" and not reply.result, (command, reply.error)
        assert "整数" in reply.notices[0] and "第 1" in reply.notices[0]
    assert original == (a.content, b.content)


@pytest.mark.parametrize(
    ("dtype", "n", "delta"),
    [
        ("uint64", 2**53, 6),
        ("int64", -(2**53), -6),
        ("int64", -(2**63), 1024),
        ("uint64", 2**63, 2048),
        ("uint64", 0, 6),
        ("int32", -1, -6),
    ],
)
def test_RS_D04_K18_03_lossless_values_retain_difference_and_area(dtype, n, delta):
    reply = execute("rs.change", Q, list(images(n, delta, dtype)))
    assert not reply.error
    s = reply.result["stats"]
    assert (s["valid"], s["stable"], s["changed"], s["area"]) == (4, 3, 1, 100)
    assert s["increase"] == int(delta > 0) and s["decrease"] == int(delta < 0)
    with ZipFile(BytesIO(base64.b64decode(reply.result["archive"]))) as bundle:
        actual = tif.imread(BytesIO(bundle.read("difference.tif")))
        np.testing.assert_array_equal(actual, [[delta, 0], [0, 0]])


def test_RS_D04_missing_values_and_unselected_layers_do_not_block_a_valid_band():
    bad = 2**56 + 6
    pair = (((12, bad), (0, 3)), ((8, 19), (1, 4)))
    file = raster(dtype="uint64", values=pair)
    with bands.open_scene([file]) as (_, page, mask):
        first = list(bands.samples(page, mask, bands=(1,)))
        np.testing.assert_array_equal(first[0][3], [[12, 0], [8, 1]])
        with pytest.raises(Issue, match="raster"):
            list(bands.samples(page, mask))
    missing = raster(str(bad), dtype="uint64", values=pair)
    with bands.open_scene([missing]) as (_, page, mask):
        second = list(bands.samples(page, mask, bands=(2,)))
        np.testing.assert_equal(second[0][3], [[np.nan, 3], [19, 4]])
