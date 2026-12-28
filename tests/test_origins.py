import json
import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_spec.provenance import verify_origins
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_zonal import parcels
from test_zonal_shp import shp

ASK = "比较两期影像，第 １ 波段，阈值 ５"
ZONE = ASK + "，按地块统计变化面积"


def test_K07_03_exact_words_across_restart_undo_branch(tmp_path):
    path = tmp_path / "来源.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    first = run(app, key, ASK, pair())["current"]["origins"]
    assert first["title"]["source"] == "default" and first["title"]["reason"]
    assert first["band"] == {"value": 1, "source": "user", "turn": 1, "quote": "第 １ 波段"}
    assert first["threshold"]["quote"] == "阈值 ５"
    app = Service(Project(path))
    second = run(app, key, "阈值改成 4")["current"]["origins"]
    assert second["threshold"]["turn"] == 2 and second["threshold"]["value"] == 4
    assert second["band"] == first["band"]
    assert run(app, key, "撤销")["current"]["origins"] == first
    third = run(app, key, "标题改成南区")["current"]["origins"]
    assert third["title"]["value"] == "南区" and third["title"]["turn"] == 4
    assert third["threshold"] == first["threshold"]
    branch = run(app, key, "查看来源")["entries"][-1]["lineage"]
    assert [x["origins"] for x in branch] == [first, third]
    assert app.db.lineage(key, 2)[-1]["origins"] == second


def test_K07_03_ask_source_and_codec_turns(tmp_path):
    app = Service(Project(tmp_path / "地块.smartapp"))
    key = app.db.create()
    assert run(app, key, ZONE, [*pair(), parcels([(0, -20, 40, 0)])])["pending"]
    assert run(app, key, "EPSG:999999")["pending"]
    result = run(app, key, "地块源 EPSG： 4547")["current"]["origins"]
    assert result["band"]["turn"] == 1
    assert result["source"]["quote"] == "EPSG： 4547" and result["source"]["turn"] == 3
    assert run(app, key, "阈值改为4")["current"]["origins"]["source"] == result["source"]
    key = app.db.create()
    choice = run(app, key, ZONE, [*pair(), *shp(False)])["entries"][-1]
    result = run(app, key, choice["options"][0])["current"]["origins"]
    assert result["band"]["turn"] == 1
    assert result["source"]["source"] == "inferred" and "PRJ" in result["source"]["reason"]
    assert result["source"]["value"] == 4547
    assert app.db.lineage(key, 1)[0]["origins"] == result


@pytest.mark.parametrize(
    "change",
    [
        {"value": 7},
        {"value": True},
        {"turn": 2},
        {"quote": "未出现"},
        {"source": "inferred"},
        {"quote": ""},
        {"turn": 0},
    ],
)
def test_K07_03_reject_unverified_sources(change):
    user = {"value": 1, "turn": 1, "quote": "第1层", "source": "user"}
    with pytest.raises(Issue, match="integrity"):
        verify_origins({"band": user | change}, {"band": 1}, [{"user": "第1层"}])


def test_K07_03_resume_legacy_question_without_fabricating_quotes(tmp_path):
    app = Service(Project(tmp_path / "旧追问.smartapp"))
    key = app.db.create()
    run(app, key, ZONE, [*pair(), parcels([(0, -20, 40, 0)])])
    with sqlite3.connect(app.db.path) as db:
        entries = json.loads(db.execute("SELECT entries FROM chats").fetchone()[0])
        entries[0].pop("pendingOrigins")
        db.execute("UPDATE chats SET entries=?", (json.dumps(entries),))
    origins = run(app, key, "EPSG:4547")["current"]["origins"]
    assert origins["source"]["turn"] == 2
    for name in ("band", "threshold"):
        assert origins[name]["source"] == "unknown" and "quote" not in origins[name]


def test_K07_03_lineage_rechecks_exact_turn(tmp_path):
    app = Service(Project(tmp_path / "核对.smartapp"))
    key = app.db.create()
    run(app, key, ASK, pair())
    run(app, key, ASK, pair())
    with sqlite3.connect(app.db.path) as db:
        entries = json.loads(db.execute("SELECT entries FROM chats").fetchone()[0])
        entries[0]["user"] = "字句已更改"
        db.execute("UPDATE chats SET entries=?", (json.dumps(entries),))
    with pytest.raises(Issue, match="integrity"):
        app.db.lineage(key, 1)
