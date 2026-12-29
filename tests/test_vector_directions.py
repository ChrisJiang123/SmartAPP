"""Re-propose fully labelled statements. A pair of codes never authorizes a direction."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_tools.project import Project
from test_buffer_guide import layers
from test_declared_buffer import school
from test_lineage import run

ORDER = [
    ("EPSG:4490，EPSG:4547", "源 EPSG:4490，计算投影 EPSG:4547"),
    ("EPSG:4547、EPSG:4490", "计算投影 EPSG:4547、源 EPSG:4490"),
    ("源EPSG:4490 与 EPSG:4547", "源EPSG:4490 与 计算投影 EPSG:4547"),
    ("EPSG:4490，计算投影 EPSG:4547", "源 EPSG:4490，计算投影 EPSG:4547"),
    ("ＥＰＳＧ：４５４７，ＥＰＳＧ：４４９０", "计算投影 ＥＰＳＧ：４５４７，源 ＥＰＳＧ：４４９０"),
]


@pytest.mark.parametrize("codes,expected", ORDER)
def test_K02_02_K18_03_clarify_complete_direction_and_keep_instruction(tmp_path, codes, expected):
    app = Service(Project(tmp_path / "方向.smartapp"))
    k = app.db.create()
    tail = "，用 CSV 点表做半公里缓冲区，按地块统计覆盖面积（km²），导出地块未覆盖面图层。"
    state = run(app, k, codes + tail, layers())
    assert not state["current"] and state["pending"]
    entry = state["entries"][-1]
    assert entry.get("options") == [expected + tail]
    plan = parse(entry["options"][0], None, True)
    assert plan.action == "buffer" and plan.query["epsg"] == 4547 and plan.query["source"] == 4490
    assert plan.query["sites_format"] == "csv" and plan.query["area_unit"] == "平方公里"
    assert plan.query["export_uncovered"] and plan.query["radius"] == 500


def test_K02_02_K07_03_two_valid_directions_do_not_preselect(tmp_path):
    app = Service(Project(tmp_path / "两种.smartapp"))
    k = app.db.create()
    state = run(app, k, "EPSG:4526 和 EPSG:4547，学校周边100米缓冲区", school())
    entry = state["entries"][-1]
    assert state["pending"] and not state["current"]
    options = entry["options"]
    assert len(options) == 2
    candidates = [parse(s, None, True).query for s in options]
    assert {(q["source"], q["epsg"]) for q in candidates} == {(4526, 4547), (4547, 4526)}
    chosen = next(s for s in options if "源 EPSG:4547" in s)
    out = run(app, k, chosen)["current"]
    assert out["query"]["source"] == 4547 and out["crs"] == 4526
    assert out["origins"]["source"]["turn"] == out["origins"]["epsg"]["turn"] == 2
    assert run(app, k, "撤销")["current"] is None


def test_K02_02_K07_03_direction_then_distance_after_reopen(tmp_path):
    path = tmp_path / "两步.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    initial = run(app, k, "EPSG:4547、EPSG:4490，学校周边2，统计地块覆盖面积。", layers())
    assert not initial["current"]
    (option,) = initial["entries"][-1]["options"]
    app = Service(Project(path))
    follow = run(app, k, option)
    assert not follow["current"] and follow["entries"][-1]["options"] == ["2米", "2000米"]
    result = run(app, k, "2公里")["current"]
    assert result["query"]["radius"] == 2000 and result["crs"] == 4547
    assert result["origins"]["source"]["turn"] == 2 and result["origins"]["radius"]["turn"] == 3


@pytest.mark.parametrize(
    "codes",
    [
        "源EPSG:999999",
        "源EPSG:4979",
        "计算投影EPSG:4326",
        "计算投影EPSG:2263",
        "源EPSG:4490，计算投影EPSG:",
        "源EPSG:4490，源EPSG:4547",
        "源EPSG:4490，计算投影EPSG:4547，另用EPSG:4546",
        "EPSG:4490，EPSG:4490",
        "EPSG:4490或EPSG:4547",
        "EPSG:4490转EPSG:4547",
        "EPSG:4490，EPSG:4326",
        "EPSG:4326，EPSG:4547",
        "EPSG:4490，EPSG:999999",
        "计算投影请用EPSG:4490",
        "源 EPSG:44 90",
        "EPSG:4490，EPSG:4547，另选4546",
        "EPSG:4490，EPSG:4547，删除文件",
        "EPSG:4490，EPSG:4547，" + " " * 1963,
        "EPSG:4547，EPSG:4547",
    ],
)
def test_K02_02_K18_03_conflict_or_excess_never_produces_direction(tmp_path, codes):
    app = Service(Project(tmp_path / "拒绝.smartapp"))
    k = app.db.create()
    state = run(app, k, codes + "，学校周边300米缓冲区", layers())
    assert not state["current"] and not state["entries"][-1].get("options")
