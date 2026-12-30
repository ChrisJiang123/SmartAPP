"""Exact power-of-two scales isolate subtraction loss from input or scale rounding."""

from decimal import Decimal
from fractions import Fraction

import pytest
from sa_tools.registry import execute
from test_raster_nodata import raster
from test_zonal import parcels

QUERY = {"band": 1, "threshold": 1}


def scaled(n, name, *, dtype="uint64", scale=2**-56, nodata=()):
    exact = format(Decimal.from_float(scale), "f")
    xml = f'<GDALMetadata><Item name="SCALE" role="scale" sample="0">{exact}</Item></GDALMetadata>'
    return raster(
        *nodata,
        dtype=dtype,
        values=((n, 0), (18, 1)),
        name=name,
        extra=((42112, "s", 0, xml, False),),
    )


def scene(a, b, **options):
    return [scaled(a, "前期.tif", **options), scaled(b, "后期.tif", **options)]


@pytest.mark.parametrize(
    ("a", "b", "dtype"),
    [
        (1, 2**56, "uint64"),
        (2**56, 1, "uint64"),
        (-1, -(2**56), "int64"),
        (-(2**56), -1, "int64"),
        (-1, 2**56, "int64"),
        (2**56, -1, "int64"),
    ],
)
def test_K18_03_RS_D04_exact_inputs_can_still_lose_an_integer_in_subtraction(a, b, dtype):
    assert int(float(a)) == a and int(float(b)) == b
    raw = b - a
    assert int(float(raw)) != raw
    assert Fraction(abs(raw), 2**56) != 1
    files = scene(a, b, dtype=dtype)
    for command, query, attachments in (
        ("rs.change", QUERY, files),
        ("rs.zonal", QUERY | {"source": 4547}, [*files, parcels([(0, -20, 20, 0)])]),
    ):
        result = execute(command, query, attachments)
        assert result.error == "raster" and not result.result
        assert all(word in result.notices[0] for word in ("第 1 层", "差值", "精度"))


@pytest.mark.parametrize(
    ("a", "b", "scale", "up", "down"),
    [
        (0, 2**56, 2**-56, 1, 0),
        (2**56, 0, 2**-56, 0, 1),
        (8, 2**56, 2**-56, 0, 0),
        (0, 2**56, -(2**-56), 0, 1),
        (2**56, 2**56 + 16, 1.0, 1, 0),
        (2**56, 2**56, 1.0, 0, 0),
    ],
)
def test_K18_03_RS_D04_representable_integer_differences_retain_the_declared_limit(
    a, b, scale, up, down
):
    reply = execute("rs.change", QUERY, scene(a, b, scale=scale))
    assert not reply.error
    stats = reply.result["stats"]
    assert (stats["increase"], stats["decrease"], stats["area"]) == (up, down, 100 * (up + down))


def test_K18_03_RS_D04_missing_in_one_period_is_not_a_subtraction():
    files = [scaled(1, "a.tif", nodata=("1",)), scaled(2**56, "b.tif")]
    reply = execute("rs.change", QUERY, files)
    assert not reply.error
    stats = reply.result["stats"]
    assert (stats["valid"], stats["invalid"], stats["changed"]) == (2, 2, 0)
