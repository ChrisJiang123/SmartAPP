"""Cross-check published parameter metadata against each command's execution model."""

import json

import pytest
from sa_tools.registry import COMMANDS, describe


@pytest.mark.parametrize("name", list(COMMANDS))
def test_K03_01_K18_02_known_defaults_and_roles(name):
    info = describe(name)
    assert info["name"] and info["description"] and info["outputs"] and info["resources"]
    assert type(info["deterministic"]) is bool
    props = info["schema"]["properties"]
    defaults = {k: v["default"] for k, v in props.items() if "default" in v}
    assert info["defaults"] == defaults
    for field, spec in props.items():
        assert spec.get("description"), (name, field)
        if field in defaults:
            assert spec.get("x-default-source"), (name, field)
        else:
            assert field in info["schema"]["required"]
            assert "x-default-source" not in spec
    assert json.loads(json.dumps(info)) == info


def test_K03_01_K03_02_distance_band_angle_and_source_units():
    def schema(name, key):
        return describe(name)["schema"]["properties"][key]

    assert schema("gis.buffer", "radius")["x-unit"] == "m"
    assert schema("crs.custom", "false_north")["x-unit"] == "m"
    assert schema("crs.project", "meridian")["x-unit"] == "degree"
    assert schema("rs.zonal", "threshold")["x-unit"] == "source"
    assert schema("rs.ndvi", "red_band")["x-unit"] == "band-index"
    assert schema("rs.change", "band")["exclusiveMinimum"] == 0
    assert "EPSG" in schema("survey.helmert", "target_epsg")["description"]
    assert "3" in schema("crs.project", "width")["x-default-source"]
    assert "target" not in describe("crs.web")["defaults"]


def test_K03_01_outputs_and_resources_match_registered_jobs():
    for name in ("gis.buffer_archive", "survey.archive", "rs.ndvi_archive"):
        assert describe(name)["outputs"] == ["zip"]
    assert "geotiff" in describe("rs.ndvi")["outputs"]
    assert "zip" in describe("rs.zonal")["outputs"]
    assert "pixel" in describe("rs.change")["resources"]
    assert not describe("project.expire")["deterministic"]
    assert "files" in describe("data.unpack")["outputs"]
    assert "point" in describe("crs.custom")["resources"]
