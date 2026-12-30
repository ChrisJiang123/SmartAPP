"""A damaged declaration must not turn a real zero into an empty pixel."""

import base64
from io import BytesIO

import numpy as np
import pytest
import tifffile as tif
from sa_spec.models import File
from sa_tools.registry import execute
from test_change import Q
from test_zonal import PARAMS, parcels


def raster(*nodata, dtype="uint8", extra=(), name="前期.tif", values=((0, 10), (32, 11))):
    buf = BytesIO()
    tags = [
        (33550, "d", 3, (10.0, 10.0, 0.0), False),
        (33922, "d", 6, (0.0, 0.0, 0.0, 500000.0, 3321000.0, 0.0), False),
        (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
        *((42113, "s", 0, s, False) for s in nodata),
        *extra,
    ]
    tif.imwrite(
        buf,
        np.array(values, dtype=dtype),
        metadata=None,
        photometric="minisblack",
        planarconfig="contig" if np.ndim(values) == 3 else None,
        extratags=tags,
    )
    return File(name=name, content=base64.b64encode(buf.getvalue()).decode())


@pytest.mark.parametrize(
    ("kind", "missing"),
    [
        ("uint8", ("not-a-number",)),
        ("uint8", ("256",)),
        ("uint8", ("-9999",)),
        ("uint8", ("1.2",)),
        ("uint8", ("10", "32")),
        ("uint8", ("1_0",)),
        ("int16", ("NaN",)),
        ("int16", ("-32769",)),
        ("float32", ("1e80",)),
        ("float32", ("1e-80",)),
        ("float64", ("1e9999",)),
        ("float64", ("1e-9999",)),
    ],
)
def test_K18_03_RS_D04_invalid_declared_nodata_never_excludes_zero(kind, missing):
    wrong = raster(*missing, dtype=kind)
    clean = raster(dtype=kind, name="后期.tif")
    out = execute("rs.change", Q, [wrong, clean])
    assert out.error == "raster" and not out.result
    assert "前期.tif" in out.notices[0] and "无数据值" in out.notices[0]


def test_RS_D04_K18_03_RS_F02_bad_value_blocks_before_selection_or_pixel_math():
    before = raster()
    after = raster("256", name="后期.tif")
    records = [
        ("rs.bands", {}, [after]),
        ("rs.ndvi", {}, [after]),
        ("data.check", {}, [after]),
        ("rs.check_pair", {"band": 1}, [before, after]),
        ("rs.change", Q, [before, after]),
        ("rs.zonal", PARAMS, [before, after, parcels([(0, -20, 20, 0)])]),
    ]
    for op, query, files in records:
        error = execute(op, query, files)
        assert error.error == "raster" and not error.result, (op, error)
        assert "后期.tif" in error.notices[0] and "无数据值" in error.notices[0]
    summary = execute("data.summary", {}, [before, after]).result
    assert summary["issues"] == ["raster"] and "无数据值" in summary["summary"]
    assert not summary["layers"][0]["issues"]


@pytest.mark.parametrize(
    ("kind", "missing", "valid"),
    [
        ("uint8", (), 4),
        ("uint8", ("0",), 3),
        ("uint8", ("+10",), 3),
        ("uint8", ("255",), 4),
        ("int16", ("-32768",), 4),
        ("float32", ("-0.0",), 3),
        ("float32", ("1e1",), 3),
        ("float64", ("NaN",), 4),
        ("float64", ("-inf",), 4),
    ],
)
def test_K18_03_RS_D04_numeric_blank_and_nonfinite_values_keep_their_meaning(kind, missing, valid):
    file = raster(*missing, dtype=kind)
    checked = execute("rs.change", Q, [file, raster(dtype=kind, name="后期.tif")])
    assert not checked.error and checked.result["stats"]["valid"] == valid
    assert checked.result["stats"]["changed"] == 0
