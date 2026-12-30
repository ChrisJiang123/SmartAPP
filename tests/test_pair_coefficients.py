"""A rounded match can make different offsets look like a common calibration."""

from decimal import Decimal

import pytest
from sa_tools.registry import execute
from test_grid_metadata import thermal
from test_raster_nodata import raster
from test_zonal import parcels


def image(name, scale=None, offset=None):
    xml = "<GDALMetadata>"
    for key, value in (("scale", scale), ("offset", offset)):
        if value is not None:
            xml += f'<Item name="{key.upper()}" role="{key}" sample="0">{value}</Item>'
    xml += "</GDALMetadata>"
    return raster(name=name, extra=((42112, "s", 0, xml, False),))


def misaligned():
    return [image("前期.tif", offset=str(2**53)), image("后期.tif", offset=str(2**53 + 1))]


def test_K18_03_RS_D04_equal_pixels_cannot_cancel_different_offsets():
    # Four 10 m × 10 m cells. With a unit offset change the physical difference
    # is exactly +1 everywhere, even though the raw samples have not changed.
    assert float(2**53) == float(2**53 + 1)
    assert (2**53 + 1) - 2**53 == 1
    for files in (misaligned(), misaligned()[::-1]):
        args = {"band": 1, "threshold": 1}
        for name, params, inputs in (
            ("rs.check_pair", {"band": 1}, files),
            ("rs.change", args, files),
            ("rs.zonal", args | {"source": 4547}, [*files, parcels([(0, -20, 20, 0)])]),
        ):
            reply = execute(name, params, inputs)
            assert reply.error == "pair_calibration" and not reply.result
            assert all(s in reply.notices[0] for s in ["第 1 层", "偏移", "舍入"])
            assert str(2**53) not in reply.notices[0]


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("1", "1.00000000000000001"),
        ("-2", "-2.00000000000000001"),
        ("0.1", "0.100000000000000008"),
        ("1e-6", "0.0000009999999999999999999999"),
    ],
)
def test_K18_03_RS_D04_only_compare_the_selected_layer(left, right):
    assert Decimal(left) != Decimal(right) and float(left) == float(right)
    files = [thermal(90, scale=left), thermal(110, scale=right)]
    assert not execute("rs.check_pair", {"grid_only": True}, files).error
    assert not execute("rs.check_pair", {"band": 1}, files).error
    reply = execute("rs.check_pair", {"band": 2}, files)
    assert reply.error == "pair_calibration" and not reply.result
    assert all(s in reply.notices[0] for s in ["第 2 层", "比例", "舍入"])


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ((None, None), ("1.0", "-0")),
        (("-1", "1E-9"), ("-1.000", "0.00000000100")),
        (("0.1", "2e3"), ("10e-2", "2000.00")),
        (("1.00000000000000001", "0"), ("1.000000000000000010", "+0.0")),
    ],
)
def test_K18_03_equivalent_decimal_notation_preserves_results(first, second):
    files = [image("前期.tif", *first), image("后期.tif", *second)]
    reply = execute("rs.change", {"band": 1, "threshold": 1}, files)
    assert not reply.error
    assert reply.result["stats"]["valid"] == 4
    assert reply.result["stats"]["changed"] == 0
    assert reply.result["stats"]["area"] == 0
    assert reply.model_dump_json()
