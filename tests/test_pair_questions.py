"""A two-scene request must keep verified fields while asking for missing numbers."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_zonal import parcels


@pytest.mark.parametrize(
    "suffix", ["", "，按地块统计变化面积", "，按地块统计变化面积，地块源 EPSG:4547"]
)
@pytest.mark.parametrize(
    "given,missing,bad,answer",
    [
        ("第１波段", "阈值", "阈值5.0.1", "阈值５"),
        ("阈值５", "波段", "第1.5波段", "第１波段"),
    ],
)
def test_K07_03_K18_03_resume_pair_after_wrong_reply_and_reopen(
    tmp_path, suffix, given, missing, bad, answer
):
    path = tmp_path / "参数.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    files = pair()
    if suffix:
        files.append(parcels([(0, -20, 10, 0)]))
    first = run(app, k, "比较两期影像，" + given + suffix, files)
    assert not first["current"] and first["pending"]
    prompt = first["entries"][-1]["answer"]
    assert missing in prompt and "距离" not in prompt and "？" in prompt
    assert not first["entries"][-1].get("options")
    failed = run(app, k, bad)
    assert not failed["current"] and failed["pending"] == first["pending"]
    assert missing in failed["entries"][-1]["answer"]
    app = Service(Project(path))
    assert run(app, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 0
    final = run(app, k, answer)
    if suffix and "EPSG" not in suffix:
        assert not final["current"] and "源坐标系" in final["entries"][-1]["answer"]
        final = run(app, k, "地块源 EPSG:4547")
    output = final["current"]
    assert output["version"] == 1 and output["count"] == 2 and not final["pending"]
    for field, word in [("band", "第１波段"), ("threshold", "阈值５")]:
        record = output["origins"][field]
        assert record["quote"] == word and record["turn"] == (1 if word == given else 4)
    if suffix:
        assert output["zonal"]["inside"]["area"] == 100
        assert output["origins"]["source"]["turn"] == (1 if "EPSG" in suffix else 5)
    assert run(app, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 1


@pytest.mark.parametrize(
    "bad",
    [
        "第1波段，限指定片区",
        "阈值1米",
        "第1.5波段",
        "第1，5波段",
        "第1波段，阈值未知",
        "第1波段，只统计增加的像元",
        "第1波段，按地块统计变化面积，地块源EPSG:999999",
    ],
)
def test_K07_03_never_save_part_of_an_invalid_request(tmp_path, bad):
    app = Service(Project(tmp_path / "不漏条件.smartapp"))
    k = app.db.create()
    state = run(app, k, "比较两期影像，" + bad, pair())
    assert not state["current"] and "pairPending" not in state["entries"][-1]
    assert not run(app, k, "阈值5")["current"]


def test_K18_03_data_and_band_constraints_survive_questions(tmp_path):
    app = Service(Project(tmp_path / "换图.smartapp"))
    k = app.db.create()
    assert run(app, k, "比较两期单波段影像，阈值5", pair())["pending"]
    rejected = run(app, k, "第2波段")
    assert not rejected["current"] and rejected["pending"]
    assert not run(app, k, "第1波段", pair())["current"]
    state = run(app, k, "比较两期影像，第1波段，阈值6", pair())
    assert state["current"]["version"] == 1 and state["current"]["count"] == 0
    assert state["current"]["origins"]["threshold"]["turn"] == 4


def test_K07_03_K18_03_partial_request_does_not_reuse_completed_threshold(tmp_path):
    app = Service(Project(tmp_path / "先前阈值.smartapp"))
    k = app.db.create()
    current = run(app, k, "比较两期影像，第1波段，阈值5", pair())["current"]
    state = run(app, k, "比较两期影像，第1波段", pair())
    assert state["pending"] and state["current"] == current
    assert "阈值" in state["entries"][-1]["answer"]
    next_result = run(app, k, "阈值6")["current"]
    assert next_result["count"] == 0 and next_result["version"] == 2
    assert next_result["origins"]["band"]["turn"] == 2
    assert run(app, k, "撤销")["current"] == current


@pytest.mark.parametrize("first,second", [("第１波段", "阈值５"), ("阈值５", "第１波段")])
def test_K07_03_K18_03_pair_reply_while_previous_turn_is_running(tmp_path, first, second):
    from test_service import ready

    app = Service(Project(tmp_path / "连续补答.smartapp"))
    k = app.db.create()
    with app.lock:
        app.submit(k, "比较两期影像，" + first, pair())
        app.submit(k, second, [])
    state = ready(app, k)
    assert state["current"] and state["current"]["count"] == 2
    assert len(state["entries"]) == 1
    assert state["current"]["origins"]["band"]["turn"] == 1
    assert state["current"]["origins"]["threshold"]["turn"] == 1
