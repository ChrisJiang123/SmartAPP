"""Reject invalid layer numbers ahead of opening the input, with a band-specific hint."""

import json

import pytest
from sa_spec import zh
from sa_tools.registry import execute
from test_cli import invoke
from test_ndvi import scene


@pytest.mark.parametrize(
    ("command", "field", "params"),
    [
        ("rs.bands", "red_band", {}),
        ("rs.ndvi", "red_band", {"nir_band": 2}),
        ("rs.ndvi", "nir_band", {"red_band": 1}),
        ("rs.check_pair", "band", {}),
        ("rs.change", "band", {"threshold": 5}),
        ("rs.zonal", "band", {"threshold": 5, "source": 4547}),
    ],
)
@pytest.mark.parametrize("bad", [0, -1, True, "1", 1.5])
def test_K18_03_RS_F02_K07_03_reject_before_reading_a_scene(command, field, params, bad):
    result = execute(command, {**params, field: bad}, [])
    assert result.error == "params" and not result.result
    assert len(result.notices) == 1 and "波段" in result.notices[0] and "正整数" in result.notices[0]
    assert "500 米" not in result.notices[0]


def test_K03_06_RS_F02_bad_layer_in_a_dry_run_is_identified_without_echoing_the_data(tmp_path):
    path = tmp_path / "本地影像.tif"
    params = [{"red_band": 1, "nir_band": 2}, {"red_band": "private-value", "nir_band": 2}]
    status, error = invoke("rs.ndvi", "--dry-run", "--params", json.dumps(params), "--input", str(path))
    assert status and error["error"] == "params" and "results" not in error and not path.exists()
    assert "波段" in error["notices"][0] and "private-value" not in str(error)


def test_K07_03_RS_F02_other_parameters_do_not_trigger_the_layer_hint():
    error = execute("rs.ndvi", {"red_band": 1, "nir_band": 2, "title": ""}, [])
    assert error.error == "params" and not error.notices
    wrong = execute("rs.ndvi", {"red_band": 1, "nir_band": 1}, [scene()])
    assert wrong.error == "band_same" and "波段" in zh.ERRORS[wrong.error]
