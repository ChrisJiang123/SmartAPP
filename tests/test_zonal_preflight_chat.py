"""Preflight combined inputs, keep explicit parcel references across follow-ups."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_zonal import parcels
from test_zonal_gpkg import sample
from test_zonal_shp import shp

ASK = [
    "核对两期影像，第1层，地块源EPSG:4547",
    "双时相影像第1波段能直接比较吗，宗地源投影 EPSG:4547",
    "先看看这两张图和地块能不能一起算，第１层，地块源坐标系 EPSG:4547",
]


def batch():
    return [*pair(), parcels([(0, -20, 20, 0), (20, -20, 40, 0)])]


@pytest.mark.parametrize("words", ASK)
def test_K18_03_K07_03_inspect_shuffled_parcels_then_only_supply_the_threshold(tmp_path, words):
    path = tmp_path / "联合核对.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    a, b, layer = batch()
    checked = run(app, key, words, [a, layer, b])
    assert not checked["current"] and checked["pending"]
    reply = checked["entries"][-1]
    assert "2 个地块" in reply["answer"] and "未读取像元" in reply["answer"]
    assert set(reply["pendingOrigins"]) == {"band", "source"}
    app = Service(Project(path))
    invalid = run(app, key, "阈值-1")
    assert not invalid["current"] and invalid["pending"]
    state = run(app, key, "阈值5")
    result = state["current"]
    assert result["version"] == 1 and result["zonal"]["changed"] == 2
    assert result["origins"]["band"]["turn"] == result["origins"]["source"]["turn"] == 1
    assert result["origins"]["source"]["quote"] == "EPSG:4547"
    assert result["origins"]["threshold"]["turn"] == 3
    assert run(app, key, "撤销")["current"] is None
    assert run(app, key, "重做")["current"] == result


@pytest.mark.parametrize("kind", ["shp", "gpkg", "geojson"])
def test_K01_03_K07_03_grid_only_parcel_precheck_then_supply_both_numbers(tmp_path, kind):
    path = tmp_path / "双期.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    doc = {"shp": shp(), "gpkg": [sample()], "geojson": [batch()[-1]]}[kind]
    words = "检查两期影像网格" + ("，地块源EPSG:4547" if kind == "geojson" else "")
    state = run(app, key, words, [*pair(), *doc])
    if kind == "gpkg":
        assert state["entries"][-1]["choiceKind"] == "gpkg_id"
        state = run(Service(Project(path)), key, "parcel_id")
    assert "地块" in state["entries"][-1]["answer"] and state["pending"] and not state["current"]
    state = run(Service(Project(path)), key, "第1波段，阈值5")
    current = state["current"]
    assert current["sourceCrs"] == 4547 and current["zonal"]["changed"] == 2
    source = current["origins"]["source"]
    assert source["source"] == ("user" if kind == "geojson" else "inferred")
    assert (
        current["origins"]["band"]["turn"]
        == current["origins"]["threshold"]["turn"]
        == (3 if kind == "gpkg" else 2)
    )


def test_K07_03_new_images_must_not_inherit_parcels_or_source(tmp_path):
    app = Service(Project(tmp_path / "换图.smartapp"))
    key = app.db.create()
    assert run(app, key, ASK[0], batch())["pending"]
    updated = run(app, key, "比较两期影像，第1层，阈值4", pair())["current"]
    assert "zonal" not in updated and "source" not in updated["origins"]
