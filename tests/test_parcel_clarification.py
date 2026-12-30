"""A source shared in a multi-input sentence does not identify the parcel layer."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_zonal_gpkg import sample
from test_zonal_preflight_chat import batch
from test_zonal_projection import REQUEST
from test_zonal_shp import shp

AMBIGUOUS = REQUEST + "，源 EPSG:4547"


@pytest.mark.parametrize(
    "text",
    [
        AMBIGUOUS,
        "源坐标系是 ＥＰＳＧ：４５４６，" + REQUEST,
        REQUEST.replace("，阈值５", "，源投影为EPSG:4326，阈值５"),
        "比较两期影像，第 1 波段，阈值 0.9，按地块统计变化面积，源 EPSG:4547",
    ],
)
def test_K07_03_only_band_and_threshold_are_established(text):
    request = parse(text, None, True)
    assert request.action == "ask_zonal"
    assert request.query == {"band": 1, "threshold": 0.9 if "0.9" in text else 5}
    assert request.clarify_parcel
    assert not parse(REQUEST, None, True).clarify_parcel


@pytest.mark.parametrize(
    "text",
    [
        AMBIGUOUS + "，只统计增加的像元",
        AMBIGUOUS + "，不要读影像",
        AMBIGUOUS + "，地块源EPSG:4547",
        AMBIGUOUS + "，源EPSG:4547",
        AMBIGUOUS + " 或 4546",
        AMBIGUOUS + ".2",
        AMBIGUOUS.replace("4547", "45 47"),
        AMBIGUOUS.replace("，第１波段", "").replace("4547", "45第1波段47"),
        AMBIGUOUS.replace("源", "目标"),
        AMBIGUOUS.replace("源", "后期影像源"),
        AMBIGUOUS.replace("按地块统计变化面积，", ""),
    ],
)
def test_K07_03_never_lose_a_second_directive_or_malformed_value(text):
    with pytest.raises(Issue):
        parse(text, None, True)


@pytest.mark.parametrize("kind", ["geojson", "shp", "gpkg"])
def test_K07_03_K18_03_embedded_projection_cannot_answer_which_input(tmp_path, kind):
    app = Service(Project(tmp_path / "问清来源.smartapp"))
    data = batch() if kind == "geojson" else [*pair(), *(shp() if kind == "shp" else [sample()])]
    state = run(app, app.db.create(), AMBIGUOUS, data)
    entry = state["entries"][-1]
    assert state["pending"] and not state["current"]
    assert "影像" in entry["answer"] and "地块" in entry["answer"]
    assert "地块源 EPSG" in entry["answer"]
    assert entry["zonalPending"] == {"band": 1, "threshold": 5}
    assert set(entry["pendingOrigins"]) == {"band", "threshold"}


@pytest.mark.parametrize("first", ["源 EPSG:4547", "源 EPSG:4546", "源 EPSG:4326"])
def test_K07_03_K18_03_answer_after_restart_must_cite_the_reply(tmp_path, first):
    path = tmp_path / "保留波段.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, REQUEST + "，" + first, batch())
    assert state["pending"] and not state["current"]
    for bad in ["地块源EPSG:4326", "宗地坐标系为EPSG:4546"]:
        retry = run(Service(Project(path)), key, bad)
        assert retry["pending"] == state["pending"] and not retry["current"]
    result = run(Service(Project(path)), key, "宗地坐标系是 ＥＰＳＧ：４５４７")
    current = result["current"]
    assert not result["pending"] and current["version"] == 1
    assert current["zonal"]["changed"] == 2
    assert current["origins"]["band"]["turn"] == current["origins"]["threshold"]["turn"] == 1
    assert current["origins"]["source"] == {
        "source": "user",
        "turn": 4,
        "quote": "ＥＰＳＧ：４５４７",
        "value": 4547,
    }


def test_K07_03_new_files_reset_scope_and_invalid_band_is_not_deferred(tmp_path):
    app = Service(Project(tmp_path / "新影像.smartapp"))
    key = app.db.create()
    assert run(app, key, AMBIGUOUS, batch())["pending"]
    direct = run(app, key, "比较两期影像，第1层，阈值5", pair())["current"]
    assert "zonal" not in direct and "source" not in direct["origins"]
    invalid = run(app, app.db.create(), AMBIGUOUS.replace("１波段", "２波段"), batch())
    assert not invalid["current"] and "zonalPending" not in invalid["entries"][-1]
