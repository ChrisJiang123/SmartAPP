"""A request for whole-grid validity needs its four counts in the conversation."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair, single
from test_global_validity_request import REQUESTS
from test_lineage import run
from test_service import ready


def assert_quality(answer):
    assert "两期都有效 5 个" in answer
    for text in ("仅前期无效 1 个", "仅后期无效 1 个", "两期都无效 1 个", "变化面积为 200 平方米"):
        assert text in answer
    assert answer.count("。") <= 3


@pytest.mark.parametrize("message", REQUESTS)
def test_K18_03_K07_03_validity_counts_survive_reopen_audit_and_correction(tmp_path, message):
    path = tmp_path / "全图分类.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    run(app, key, message, pair())
    run(app, key, "第1波段")
    run(app, key, "阈值5.1.2")
    run(app, key, "核对本次对话")
    app = Service(Project(path))
    done = run(app, key, "阈值5")
    assert_quality(done["entries"][-1]["answer"])
    assert done["current"]["origins"]["threshold"]["turn"] == 5


def test_K18_03_K07_09_validity_when_both_replies_arrive_immediately(tmp_path):
    app = Service(Project(tmp_path / "全图补答.smartapp"))
    k = app.db.create()
    with app.lock:
        app.submit(k, REQUESTS[0], pair())
        app.submit(k, "第1波段", [])
        app.submit(k, "阈值5", [])
    state = ready(app, k)
    assert len(state["entries"]) == 1
    assert_quality(state["entries"][-1]["answer"])


def test_K18_03_validity_counts_come_from_the_grid_not_only_changed_pixels(tmp_path):
    app = Service(Project(tmp_path / "两张小图.smartapp"))
    k = app.db.create()
    scene = [single([[1, 2], [255, 255]]), single([[9, 2], [4, 4]], name="后期.tif")]
    state = run(app, k, REQUESTS[1] + "，第1波段，阈值5", scene)
    answer = state["entries"][-1]["answer"]
    for part in ("两期都有效 2 个", "仅前期无效 2 个", "仅后期无效 0 个", "两期都无效 0 个"):
        assert part in answer
    assert "变化面积为 100 平方米" in answer


def test_K01_05_K07_09_new_comparison_clears_the_previous_request(tmp_path):
    app = Service(Project(tmp_path / "重新比较.smartapp"))
    k = app.db.create()
    run(app, k, REQUESTS[0], pair())
    run(app, k, "对比两期影像", pair())
    result = run(app, k, "第1波段，阈值5")
    answer = result["entries"][-1]["answer"]
    assert "增加 1 个像元" in answer and "两期都有效" not in answer
