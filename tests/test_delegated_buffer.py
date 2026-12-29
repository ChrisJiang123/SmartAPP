"""A request to choose the buffer radius never authorizes choosing a CRS."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_declared_buffer import school
from test_lineage import run

GOAL = "学校周边做缓冲区，按地块统计覆盖面积"
AUTHORIZATIONS = [
    "半径你定",
    "缓冲距离由你定",
    "缓冲区的半径请你来定",
    "半径：你定",
    "请你定半径",
    "你来定缓冲半径",
]


@pytest.mark.parametrize("text", AUTHORIZATIONS)
def test_K18_03_K07_03_delegated_radius_is_not_a_user_measurement(tmp_path, text):
    app = Service(Project(tmp_path / "范围.smartapp"))
    key = app.db.create()
    answer = run(app, key, f"{GOAL}，{text}，按亩输出。", school())
    out = answer["current"]
    assert out and out["query"]["radius"] == 300 and out["displayUnit"] == "亩"
    radius = out["origins"]["radius"]
    assert radius["source"] == "default" and "300" in radius["reason"]
    assert radius["reason"] in out["notices"]
    assert "预设" in answer["entries"][-1]["answer"]
    assert answer["entries"][-1]["answer"].count("。") <= 3
    fixed = run(app, key, "半径改为235米")["current"]
    assert fixed["origins"]["radius"]["quote"] == "235米"
    assert fixed["origins"]["radius"]["source"] == "user" and fixed["query"]["radius"] == 235
    assert radius["reason"] not in fixed["notices"]
    assert run(app, key, "撤销")["current"] == out
    assert run(app, key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 2


@pytest.mark.parametrize(
    "text",
    [
        "源坐标系你定",
        "源坐标系由你决定",
        "计算投影你定",
        "输入投影我不清楚",
        "源坐标系缺失",
        "我不知道坐标系",
        "未知的源坐标系",
        "源 EPSG 未知",
    ],
)
def test_K18_03_K07_03_no_delegated_crs(text):
    for instruction in (GOAL, GOAL + "，半径你定"):
        with pytest.raises(Issue, match="grid_roles"):
            parse(f"{instruction}，{text}。", None, True)


@pytest.mark.parametrize(
    "conflict",
    [
        "300米，半径你定",
        "半径你定，三百米",
        "距离2，半径你定",
        "三百，半径你定",
        "半径两百，半径你定",
        "距离你定，半径你定",
        "半径你定还是五百米",
        "不要你定",
        "不是你定",
        "半径别由你定",
        "半径三百米或五百米，你定",
        "半径你定，按社区分组",
        "半径未知，半径你定",
        "临时半径你定",
        "半径你定，单位公里",
    ],
)
def test_K18_03_K07_03_no_conflicting_delegation(conflict):
    with pytest.raises(Issue):
        parse(f"{GOAL}，{conflict}。", None, True)


def test_K18_03_K07_03_missing_source_still_asks_after_restart(tmp_path):
    path = tmp_path / "改投影.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, "计算投影 EPSG:4526，" + GOAL + "，半径你定。", school())
    ask = state["entries"][-1]
    assert state["pending"] and not state["current"] and "源" in ask["answer"]
    assert ask["bufferRequest"]["radius"] == 300 and "source" not in ask["bufferRequest"]
    app = Service(Project(path))
    assert not run(app, key, "你定")["current"]
    out = run(app, key, "源 EPSG:4547")
    result = out["current"]
    assert result["crs"] == 4526 and result["query"]["source"] == 4547
    assert result["origins"]["radius"]["source"] == "default"
    assert result["origins"]["radius"]["reason"] in result["notices"]
    assert "预设" in out["entries"][-1]["answer"]


def test_K18_03_K07_03_bare_request_keeps_roles_and_asks_for_scope(tmp_path):
    text = "用CSV点表，源 EPSG:4490，计算投影 EPSG:4547，" + GOAL + "，你定，按亩输出。"
    plan = parse(text, None, True)
    assert plan.action == "ask_grid" and "radius" not in plan.query
    assert plan.options == ("半径你定",)
    assert plan.query["source"] == 4490 and plan.query["epsg"] == 4547
    assert plan.query["sites_format"] == "csv" and plan.query["area_unit"] == "亩"
    app = Service(Project(tmp_path / "选范围.smartapp"))
    k = app.db.create()
    state = run(app, k, GOAL + "，你定，按亩输出。", school())
    ask = state["entries"][-1]
    assert ask["options"] == ["半径你定"] and "300" in str(ask["optionLabels"])
    res = run(app, k, "半径你定")["current"]
    assert res["query"]["radius"] == 300 and res["displayUnit"] == "亩"


def test_K07_03_K18_03_delegation_via_displayed_reply_and_selected_table(tmp_path):
    from test_site_columns import SELECTION, sites

    path = tmp_path / "点表.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    ask = run(
        app,
        k,
        "用CSV点表，源EPSG:4547，计算投影EPSG:4526，" + GOAL + "，你定，按亩输出。",
        [sites(**SELECTION), school()[1]],
    )["entries"][-1]
    label = ask["optionLabels"][0]
    assert "300" in label and "预设" in label
    app = Service(Project(path))
    reply = run(app, k, label)
    out = reply["current"]
    assert out and out["query"]["radius"] == 300 and out["query"]["sites_format"] == "csv"
    assert out["origins"]["radius"]["source"] == "default" and out["crs"] == 4526
    assert out["origins"]["epsg"]["turn"] == 1 and out["displayUnit"] == "亩"


def test_K18_03_K07_03_water_example_and_authorized_radius_are_distinct():
    assert parse("查一下示例水源附近的地块", None).query["radius"] == 500
    with pytest.raises(Issue):
        parse("水源半径300米，你定", None, True)
