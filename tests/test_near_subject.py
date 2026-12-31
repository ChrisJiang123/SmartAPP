"""A nearby query must check the selected reference layer, independent of file order."""

import pytest
from sa_tools.registry import describe, execute
from test_gis import Q, files


@pytest.mark.parametrize("command", ["gis.near", "gis.buffer"])
@pytest.mark.parametrize("label", ["水源", "学校", "医院", "公园", "车站", "河流", "消防站"])
def test_K03_01_K07_03_K18_03_declared_target_must_match_the_reference_file(command, label):
    inputs = files()
    inputs[0].name = label + ".geojson"
    inputs[1].name = "学校周边地块.geojson"
    before = [item.model_dump() for item in inputs]
    for args in (inputs, inputs[::-1]):
        saved = execute(command, Q | {"site_label": label}, args)
        assert not saved.error and saved.result["query"]["site_label"] == label
        assert saved.result["rows"][0]["distance"] == 500
        wrong = "医院" if label != "医院" else "水源"
        conflict = execute(command, Q | {"site_label": wrong}, args)
        assert conflict.error == "site_conflict" and not conflict.result
        inputs[0].name = "点位.geojson"
        assert not execute(command, Q | {"site_label": label}, args).error
        inputs[0].name = label + ".geojson"
    assert [item.model_dump() for item in inputs] == before


@pytest.mark.parametrize("label", ["", False, 1, "学校及医院", "医院\n", "地块"])
def test_K03_02_no_empty_compound_or_unknown_subject(label):
    assert execute("gis.near", Q | {"site_label": label}, files()).error == "params"


def test_K03_06_K07_03_old_callers_can_supply_an_unnamed_reference_layer():
    inputs = files()
    inputs[0].name = "学校.geojson"
    result = execute("gis.near", Q, inputs)
    assert not result.error and result.result["count"] == 1
    assert result.result["query"] == Q
    assert "site_label" in describe("gis.near")["defaults"]


@pytest.mark.parametrize("command", ["gis.near", "gis.buffer"])
def test_K07_03_K18_03_one_reference_contains_different_categories(command):
    inputs = files()
    inputs[0].name = "学校与医院.geojson"
    for args in (inputs, inputs[::-1]):
        for label in ("学校", "医院"):
            saved = execute(command, Q | {"site_label": label}, args)
            assert saved.error == "site_conflict" and not saved.result
        inputs[0].name = "学校附近其他学校.geojson"
        assert not execute(command, Q | {"site_label": "学校"}, args).error
        inputs[0].name = "学校与医院.geojson"
