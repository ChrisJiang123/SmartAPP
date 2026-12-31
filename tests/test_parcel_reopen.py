"""Cross-check versioned parcel reads with the unmodified source project."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_parcel_lookup import BUFFER, mapped, parcel


def test_K01_04_K07_06_K07_16_search_a_copied_project_and_undo(tmp_path):
    origin = tmp_path / "地块原图.smartapp"
    app, key, first = mapped(origin, labels=("001", "1", "西  2"))
    second = run(app, key, "改成800米")["current"]
    assert second["version"] == 2 and second["count"] == 2
    copy = shutil.copytree(origin, tmp_path / "地块副本.smartapp")
    other = Service(Project(copy))
    old = run(other, key, "第1版的地块1入选了吗")
    assert old["current"] == second
    previous = old["entries"][-1]["parcelLookup"]
    assert previous["id"] == "1" and not previous["hit"] and "row" not in previous
    latest = run(other, key, "地块1入选了吗")
    assert latest["current"] == second
    current = latest["entries"][-1]["parcelLookup"]
    assert current["id"] == "1" and current["hit"] and current["row"]["distance"] == 700
    assert run(other, key, "撤销")["current"] == first
    after = run(other, key, "地块1入选了吗")
    assert after["entries"][-1]["parcelLookup"] == previous
    wrong = run(other, key, "定位地块“西 2”")
    assert "parcelLookup" not in wrong["entries"][-1]
    assert run(other, key, "重做")["current"] == second
    assert parcel(other, key, parcel_id="1").result == current
    assert len(app.db.read(key)["entries"]) == 2


def test_K07_06_K07_16_excluded_by_side_is_not_zero_coverage(tmp_path):
    app, key, _ = mapped(tmp_path / "东侧.smartapp", BUFFER)
    east = run(app, key, "只看东边")["current"]
    assert east["version"] == 2 and len(east["rows"]) == 2
    entry = run(app, key, "定位地块2")["entries"][-1]
    assert "row" not in entry["parcelLookup"]
    assert "没有列入" in entry["answer"] and "平方米" not in entry["answer"]
    previous = run(app, key, "查看第1版的地块2")["entries"][-1]
    assert previous["parcelLookup"]["row"]["covered"] == 0


def test_K07_06_K01_04_parcel_question_does_not_take_pending_files(tmp_path):
    root = tmp_path / "继续比较.smartapp"
    app, key, first = mapped(root)
    waiting = run(app, key, "比较两期影像，第1波段", pair())
    assert waiting["pending"]
    selected = run(app, key, "地块0在哪里")
    assert selected["pending"] == waiting["pending"] and selected["current"] == first
    assert selected["entries"][-1]["parcelLookup"]["id"] == "0"
    next_state = run(Service(Project(root)), key, "阈值5")
    assert next_state["current"]["analysis"] == "change"
    assert next_state["current"]["origins"]["band"]["turn"] == 2
