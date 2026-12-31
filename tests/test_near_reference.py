"""Legacy nearby queries did not record a site label. Never mislabel the supplied layer."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import Q, files
from test_lineage import run
from test_parcel_lookup import NEAR


@pytest.mark.parametrize("subject", ["学校", "医院", "消防站", "公园", "车站", "河流", "水井"])
def test_K07_03_K07_06_K18_03_legacy_reference_needs_review(tmp_path, subject):
    app = Service(Project(tmp_path / "图层名称.smartapp"))
    key = app.db.create()
    inputs = files()
    inputs[0].name = subject + ".geojson"
    before = [item.model_dump() for item in inputs]
    state = run(app, key, NEAR, inputs)
    first = state["current"]
    assert first and first["analysis"] == "near" and first["mode"] == "explore"
    assert first["referenceReview"] == inputs[0].name
    answer = state["entries"][-1]["answer"]
    assert inputs[0].name in answer and "核对" in answer and "距水源" not in answer
    assert any(inputs[0].name in note for note in first["notices"])
    assert first["rows"][0]["distance"] == 500 and first["count"] == 1
    wrong = run(app, key, "地块0离水源多远")
    assert wrong["current"] == first and "parcelLookup" not in wrong["entries"][-1]
    second = run(app, key, "改成800米")
    assert second["current"]["count"] == 2
    assert second["current"]["referenceReview"] == inputs[0].name
    assert inputs[0].name in second["entries"][-1]["answer"]
    assert run(app, key, "撤销")["current"] == first
    assert [item.model_dump() for item in inputs] == before


def test_K03_01_K18_03_use_reference_not_parcel_filename():
    items = files()
    items[1].name = "学校周边地块.geojson"
    for inputs in (items, items[::-1]):
        saved = execute("gis.near", Q, inputs)
        assert not saved.error and "referenceReview" not in saved.result
        assert not any("学校周边地块" in note for note in saved.notices)
    items[0].name = "医院.geojson"
    for values in (items, items[::-1]):
        saved = execute("gis.near", Q, values)
        assert saved.result["referenceReview"] == "医院.geojson"
        assert any("医院.geojson" in note for note in saved.notices)
        assert execute("gis.near", Q | {"site_label": "水源"}, values).error == "site_conflict"
        named = execute("gis.near", Q | {"site_label": "医院"}, values)
        assert not named.error and "referenceReview" not in named.result
