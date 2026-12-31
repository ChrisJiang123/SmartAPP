"""Named nearby queries preserve the exact requested site across project versions."""

import shutil

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import files
from test_gis_origins import proof
from test_lineage import run
from test_parcel_lookup import NEAR


def layers(label):
    items = files()
    items[0].name = label + ".geojson"
    items[1].name = "水源区地块.geojson"
    return items


@pytest.mark.parametrize("name", ["学校", "医院", "消防站", "车站", "公园", "道路", "河流", "水井"])
def test_K01_04_K07_06_K11_03_named_near_history_and_reopen(tmp_path, name):
    original = tmp_path / "参照名称.smartapp"
    app = Service(Project(original))
    key = app.db.create()
    state = run(app, key, f"离{name}500米以内的地块有哪些", layers(name))
    record = {"source": "user", "turn": 1, "quote": name, "value": name}
    assert proof(state)["site_label"] == record and state["current"]["count"] == 1
    assert name in state["current"]["query"]["title"] and f"距{name}" in state["entries"][-1]["answer"]
    copied = shutil.copytree(original, tmp_path / "另一个位置.smartapp")
    other = Service(Project(copied))
    next_map = run(other, key, "改成800米")
    assert next_map["current"]["count"] == 2 and proof(next_map)["site_label"] == record
    check = run(other, key, f"地块1离{name}多远")
    assert check["current"] == next_map["current"]
    assert f"到{name}的最近距离为 700" in check["entries"][-1]["answer"]
    assert check["entries"][-1]["parcelLookup"]["row"]["distance"] == 700
    assert run(other, key, "撤销")["current"] == state["current"]
    assert run(other, key, "重做")["current"] == next_map["current"]
    assert proof(run(other, key, "只算东侧的地块"))["site_label"] == record
    renamed = run(other, key, "把标题改成供水范围")
    assert renamed["current"]["query"]["title"] == "供水范围"
    assert proof(renamed)["site_label"] == record and len(app.db.read(key)["entries"]) == 1


def test_K07_03_K18_03_subject_stays_attached_to_the_pending_distance(tmp_path):
    folder = tmp_path / "需要距离.smartapp"
    app = Service(Project(folder))
    key = app.db.create()
    pending = run(app, key, "查一下学校附近的地块", layers("学校"))
    assert pending["pending"] and not pending["current"]
    assert "学校" in pending["entries"][-1]["answer"]
    app = Service(Project(folder))
    first = run(app, key, "500 米")
    assert proof(first)["site_label"] == {"source": "user", "value": "学校", "turn": 1, "quote": "学校"}
    assert proof(first)["radius"]["turn"] == 2 and first["current"]["count"] == 1
    for words in (NEAR, "学校和医院周边500米的地块", "离公园800米以内的地块有哪些"):
        attempt = run(app, key, words)
        assert attempt["current"] == first["current"] and "亩" not in attempt["entries"][-1]["answer"]
    wrong = run(app, app.db.create(), "离消防站500米以内的地块有哪些", layers("学校"))
    assert not wrong["current"] and "图层" in wrong["entries"][-1]["answer"]


def test_K07_03_K07_06_unknown_sites_are_not_given_a_water_label(tmp_path):
    app = Service(Project(tmp_path / "通用.smartapp"))
    for statement in ("500米以内的地块有哪些", "半径500米缓冲区"):
        state = run(app, app.db.create(), statement, layers("点位"))
        assert state["current"] and "水源" not in state["current"]["query"]["title"]
        assert "水源" not in state["entries"][-1]["answer"]
        assert "site_label" not in state["current"]["query"]
