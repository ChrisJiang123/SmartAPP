"""Only repeated projection setup inside one command may be shared."""

from unittest.mock import patch

import pytest
from pyproj import CRS, Transformer
from sa_tools.registry import execute
from test_gis import Q as BUFFER
from test_gis import files, layer
from test_zonal import PARAMS, Q, pair, parcels


def points():
    return [layer(f"位置{i}", "Point", [[500000 + i, 3320000]]) for i in range(2)]


@pytest.mark.parametrize("name", ["data.check", "gis.buffer", "rs.change", "rs.zonal"])
def test_K02_02_K18_03_reuse_only_the_same_registered_extent_transform(name):
    query, inputs = {
        "data.check": ({}, points()),
        "gis.buffer": (BUFFER, files()),
        "rs.change": (Q, pair()),
        "rs.zonal": (PARAMS, [*pair(), parcels([(0, -20, 15, 0)])]),
    }[name]
    original = execute(name, query, inputs)
    assert not original.error
    with (
        patch.object(CRS, "from_epsg", wraps=CRS.from_epsg) as read,
        patch.object(Transformer, "from_crs", wraps=Transformer.from_crs) as inverse,
    ):
        for iteration in (1, 2):
            output = execute(name, query, inputs)
            assert output == original
            assert read.call_count == iteration
            # Point inverses forbid approximations explicitly. Keep their
            # configuration separate from the box transformation defaults.
            assert inverse.call_count == iteration * (2 if name == "gis.buffer" else 1)


def test_K02_02_K01_03_two_identical_projection_codes_still_check_every_point():
    batch = points()
    batch[1] = layer("位置1", "Point", [[500001, 0]])
    result = execute("data.check", {}, batch)
    first, second = result.result["layers"]
    assert first["issues"] == [] and second["issues"] == ["crs"]
    assert "位置1" in second["detail"]


def test_K02_02_K18_03_nested_registration_never_reuses_the_callers_transform():
    inner = []

    def note(index):
        if not inner:
            inner.append(execute("data.check", {}, points()))

    with patch.object(CRS, "from_epsg", wraps=CRS.from_epsg) as read:
        result = execute("gis.buffer", BUFFER, files(), note)
        assert inner and not inner[0].error and not result.error
        assert read.call_count == 2
