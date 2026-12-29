"""Revise one role of an explicit vector check, never of another layer or a prior map."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import layer
from test_lineage import run
from test_web_vector_extent import EAST, web_pair


@pytest.mark.parametrize(
    "reply", ["改用计算投影 EPSG:4547", "换成目标投影 ＥＰＳＧ：４５４７", "计算投影 EPSG:4547"]
)
def test_K18_03_K01_04_continue_on_the_same_pending_points(tmp_path, reply):
    path = tmp_path / "预检续问.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    data = [layer("点", "Point", [[114, 30]], 4490)]
    initial = run(app, k, "检查图层，源 EPSG:4490，计算投影 EPSG:4548", data)
    assert "计算投影 EPSG:4548" in initial["entries"][-1]["answer"]
    assert initial["pending"] and not initial["current"]
    for invalid in ("改用计算投影 EPSG:4547 或 4526", "改用 EPSG:4547", "计算投影 EPSG:999999"):
        stopped = run(app, k, invalid)
        assert stopped["pending"] == initial["pending"] and "inspection" not in stopped["entries"][-1]
    audited = run(app, k, "核对本次对话")
    assert audited["entries"][-1]["audit"]["versions"] == 0
    final = run(Service(Project(path)), k, reply)
    assert final["pending"] == initial["pending"] and not final["current"]
    row = final["entries"][-1]["inspection"][0]
    assert row["crs"] == 4490 and row["calculationCrs"] == 4547 and not row["issues"]


def test_K18_03_K01_03_fix_source_then_add_target_and_start_the_map(tmp_path):
    app = Service(Project(tmp_path / "改源.smartapp"))
    key = app.db.create()
    pending = run(app, key, "检查图层，源 EPSG:3395", web_pair(EAST))
    assert "不一致" in pending["entries"][-1]["answer"]
    correct = run(app, key, "改成源 EPSG:3857")
    assert all(r["crs"] == 3857 and not r["issues"] for r in correct["entries"][-1]["inspection"])
    result = run(app, key, "计算投影 EPSG:3395")
    assert not result["current"] and result["pending"] == pending["pending"]
    assert all(r["calculationCrs"] == 3395 for r in result["entries"][-1]["inspection"])
    draw = run(app, key, "学校周边100米缓冲，源 EPSG:3857，计算投影 EPSG:3395")
    assert draw["current"]["version"] == 1 and draw["current"]["crs"] == 3395
    assert draw["current"]["origins"]["epsg"]["turn"] == 4


def test_K01_03_K18_03_another_file_cannot_inherit_last_check(tmp_path):
    app = Service(Project(tmp_path / "替换.smartapp"))
    key = app.db.create()
    assert run(app, key, "检查图层，源 EPSG:3857", web_pair(EAST))["pending"]
    other = [layer("站", "Point", [[114, 30]], 4490)]
    rejected = run(app, key, "改用计算投影 EPSG:3395", other)
    assert not rejected["current"] and "inspection" not in rejected["entries"][-1]
    checked = run(app, key, "检查数据", other)
    assert checked["entries"][-1]["inspection"][0]["crs"] == 4490
    again = run(app, key, "计算投影 EPSG:3395")
    assert not again["current"] and "inspection" not in again["entries"][-1]
