"""Use the same unrounded totals for the desktop area ledger and raw files."""

import math

import pytest
from sa_tools.registry import execute, sample_files


@pytest.mark.parametrize("side", ["all", "east", "west"])
@pytest.mark.parametrize(
    "unit,factor", [("平方米", 1.0), ("公顷", 1e-4), ("亩", 15 / 10000), ("平方公里", 1e-6)]
)
def test_K18_03_buffer_ledger_uses_selected_parcels(side, unit, factor):
    q = {"side": side, "radius": 500, "unit": "m", "title": "覆盖", "area_unit": unit}
    result = execute("gis.buffer", q, sample_files()).result
    assert result["displayFactor"] == factor
    assert result["displayArea"] == result["covered"] * factor
    for key in ["area", "remaining", "covered"]:
        assert result[key] == math.fsum(r[key] for r in result["rows"])
    assert math.isclose(
        result["area"], result["covered"] + result["remaining"], rel_tol=1e-8, abs_tol=1e-5
    )
    assert math.isclose(
        result["zoneArea"], result["covered"] + result["outside"], rel_tol=1e-8, abs_tol=1e-5
    )
    assert result["outside"] > 0 and result["remaining"] > 0
    assert len(result["rows"]) == {"all": 164, "east": 84, "west": 80}[side]
