"""A decimal scale can move the floating product across an inclusive threshold."""

from fractions import Fraction

import pytest
from sa_tools.registry import execute
from test_raster_nodata import raster
from test_zonal import parcels


def layer(name, values, scale, *, dtype="uint8", missing=(), index=0):
    text = (
        f'<GDALMetadata><Item name="SCALE" role="scale" sample="{index}">{scale}</Item></GDALMetadata>'
    )
    return raster(*missing, dtype=dtype, name=name, values=values, extra=((42112, "s", 0, text, False),))


def scaled_pair(units, scale, **options):
    return [
        layer("前期.tif", ((4, 1), (2, 0)), scale, **options),
        layer("后期.tif", ((4, 1), (2, units)), scale, **options),
    ]


@pytest.mark.parametrize(
    ("units", "scale", "threshold", "should_count"),
    [
        (3, "0.3", 0.9, True),
        (7, "-0.7", 4.9, True),
        (1, "0.99999999999999999", 1, False),
        (1, "-0.99999999999999999999999999999999", 1, False),
    ],
)
def test_K18_03_RS_D04_exact_and_machine_class_must_agree(units, scale, threshold, should_count):
    assert (units * abs(Fraction(scale)) >= Fraction(str(threshold))) == should_count
    assert (units * abs(float(scale)) >= threshold) != should_count
    files = scaled_pair(units, scale)
    q = {"band": 1, "threshold": threshold}
    for pair in (files, files[::-1]):
        for command, params, inputs in (
            ("rs.change", q, pair),
            ("rs.zonal", q | {"source": 4547}, [*pair, parcels([(0, -20, 20, 0)])]),
        ):
            result = execute(command, params, inputs)
            assert result.error == "raster" and not result.result
            assert all(x in result.notices[0] for x in ["第 1 层", "比例", "阈值", "第 2 行", "第 2 列"])


@pytest.mark.parametrize(
    ("units", "scale", "threshold", "up", "down"),
    [
        (2, "0.3", 0.9, 0, 0),
        (4, "0.3", 0.9, 1, 0),
        (3, "0.1", 0.3, 1, 0),
        (3, "-1e-1", 0.3, 0, 1),
        (1, "1.000000000000000000000001", 1, 1, 0),
        (1, "1e-320", 1, 0, 0),
    ],
)
def test_K18_03_RS_D04_same_class_needs_no_adjustment(units, scale, threshold, up, down):
    q = {"band": 1, "threshold": threshold}
    reply = execute("rs.change", q, scaled_pair(units, scale))
    assert not reply.error
    stats = reply.result["stats"]
    assert (stats["increase"], stats["decrease"], stats["area"]) == (up, down, (up + down) * 100)
