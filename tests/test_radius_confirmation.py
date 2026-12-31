"""Require a new distance before calculating from legacy rounded input."""

import pytest
from sa_agent.gis_origins import gis_origins
from sa_agent.work import Service
from sa_tools.project import ChatPosition, Project, ProjectRef
from sa_tools.registry import execute
from test_declared_buffer import school
from test_lineage import run
from test_project_audit import check
from test_radius_history import earlier_distance
from test_radius_precision import BELOW, ROUNDED


@pytest.mark.parametrize("buffer", [False, True])
def test_K07_20_K01_05_do_not_reuse_old_rounded_radius_after_reopen_or_undo(tmp_path, buffer):
    path = tmp_path / "延续.smartapp"
    old, key = earlier_distance(path, buffer=buffer)
    original = old.db.read(key)["current"]
    app = Service(Project(path))
    follow = "面积改成公顷" if buffer else "只看东边"
    request = "半径改为" if buffer else "改为"
    refused = run(app, key, follow)
    assert refused["current"] == original and "原话" in refused["entries"][-1]["answer"]
    restored = run(app, key, request + "500米")["current"]
    assert restored["version"] == 2
    assert restored["origins"]["radius"]["quote"] == "500米"
    assert restored["origins"]["radius"]["turn"] == 3
    assert run(app, key, follow)["current"]["version"] == 3
    assert run(app, key, "撤销")["current"] == restored
    assert run(app, key, "撤销")["current"] == original
    again = run(app, key, follow)
    assert again["current"] == original and "距离" in again["entries"][-1]["answer"]
    if not buffer:
        corrected = run(app, key, request + BELOW + "米")["current"]
        assert corrected["count"] == 0 and corrected["query"]["radius"] == float(BELOW)
    assert check(app, key).result["radiusReview"] == [1]


@pytest.mark.parametrize("buffer", [True, False])
def test_K07_20_K18_03_rename_keeps_distance_warning_in_the_turn(tmp_path, buffer):
    app, key = earlier_distance(tmp_path / "备注.smartapp", buffer=buffer)
    before = app.db.read(key)["current"]
    change = run(app, key, "标题改成待核对")
    after = change["current"]
    assert after["version"] == 2 and after["notices"] == before["notices"]
    assert after["origins"]["radius"] == before["origins"]["radius"]
    reply = change["entries"][-1]
    assert "原话" in reply["answer"] and "距离" in reply["notices"][-1]
    assert check(app, key).result["radiusReview"] == [1, 2]


def test_K01_05_K18_03_explicit_download_replays_recorded_distance(tmp_path):
    app, key = earlier_distance(tmp_path / "旧下载.smartapp", buffer=True)
    ref = ProjectRef(app.db.path, key)
    old = execute("gis.buffer_archive", {"version": 1}, [], workspace=ref)
    assert not old.error and any("距离" in note and "原话" in note for note in old.notices)
    revised = run(app, key, "半径改为50米并导出")
    entry = revised["entries"][-1]
    assert entry["bufferBundle"]["version"] == 2 and "原话" not in entry["answer"]
    earlier = run(app, key, "导出第1版地块覆盖包")
    assert earlier["current"] == revised["current"]
    entry = earlier["entries"][-1]
    assert "距离" in entry["answer"] and "原话" in entry["answer"]
    assert entry["answer"].count("。") <= 3 and "仅供探索" in entry["answer"]
    assert entry["bufferBundle"]["sha256"] == old.result["sha256"]
    assert execute("gis.buffer_archive", {"version": 1}, [], workspace=ref).result == old.result
    assert "原话" not in run(app, key, "导出第2版地块覆盖包")["entries"][-1]["answer"]


def test_K07_20_K01_05_projected_reply_kept_when_earlier_metres_were_rounded(tmp_path):
    path = tmp_path / "投影追问.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    raw = "学校周边" + ROUNDED + "米缓冲区，源 EPSG:4547"
    plan = {
        "unit": "m",
        "radius": 500.0,
        "source": 4547,
        "side": "all",
        "title": "学校覆盖",
        "site_label": "学校",
    }
    entry = {"user": raw, "answer": "请说明计算投影。", "bufferRequest": plan}
    entry["pendingOrigins"] = gis_origins(plan, [raw], {}, [entry])
    app.db.save(key, entry, expected=ChatPosition(0, 0, None), files=school(), pending=True)
    reopened = Service(Project(path))
    reply = run(reopened, key, "计算投影 EPSG:4526")
    latest = reply["entries"][-1]
    assert reply["pending"] and not reply["current"]
    assert "原话" in latest["answer"] and "radius" not in latest["bufferRequest"]
    assert latest["pendingOrigins"]["epsg"]["turn"] == 2
    result = run(reopened, key, "300米")["current"]
    assert result["query"]["radius"] == 300 and result["query"]["epsg"] == 4526
    assert result["origins"]["radius"]["turn"] == 3


@pytest.mark.parametrize(
    "words,side", [("只看东边", "east"), ("请只看西侧的地块", "west"), ("只看东边那片", "east")]
)
def test_K07_20_side_filter_requires_complete_words_and_correct_radius(tmp_path, words, side):
    app, key = earlier_distance(tmp_path / "方向.smartapp", value="500米")
    first = app.db.read(key)["current"]
    assert run(app, key, words + "，只要耕地")["current"] == first
    state = run(app, key, words)["current"]
    assert state["query"]["side"] == side and state["query"]["radius"] == 500
    assert state["origins"]["radius"]["turn"] == 1 and state["origins"]["side"]["turn"] == 3
