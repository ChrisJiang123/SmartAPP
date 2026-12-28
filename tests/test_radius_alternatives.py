"""Keep the exact units of available alternatives. Out-of-range choices never run."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_declared_buffer import school
from test_lineage import run


@pytest.mark.parametrize(
    "a,b,choice,label,excluded",
    [
        ("三百米", "一百公里", "300米", "三百米", "一百公里"),
        ("５１ ＫＭ", "半公里", "500米", "半公里", "５１ ＫＭ"),
        ("五十公里半", "0.01米", "0.01米", "0.01米", "五十公里半"),
        ("五万米", "50001米", "50000米", "五万米", "50001米"),
    ],
)
def test_K18_03_K07_03_one_usable_radius_still_asks(tmp_path, a, b, choice, label, excluded):
    path = tmp_path / "半径.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    state = run(app, k, f"半径{a}或{b}，统计地块覆盖面积，按亩显示", school())
    message = state["entries"][-1]
    assert not state["current"] and state["pending"]
    assert message["options"] == [choice] and message["optionLabels"] == [label]
    assert excluded in message["answer"] and excluded in str(message["notices"])
    app = Service(Project(path))
    bad = run(app, k, excluded)
    assert bad["pending"] and not bad["current"] and bad["entries"][-1]["optionLabels"] == [label]
    turn = run(app, k, label)
    result = turn["current"]
    assert result["query"]["radius"] == float(choice[:-1]) and result["displayUnit"] == "亩"
    assert result["origins"]["radius"]["quote"] == label and result["origins"]["radius"]["turn"] == 3
    assert run(app, k, "撤销")["current"] is None


def test_K18_03_competing_distances_keep_projected_roles(tmp_path):
    app = Service(Project(tmp_path / "选值.smartapp"))
    k = app.db.create()
    pending = run(app, k, "学校周边三百米或六十公里缓冲，源EPSG:4547", school())
    entry = pending["entries"][-1]
    assert "六十公里" in entry["answer"] and "计算投影" in entry["answer"]
    assert not pending["current"] and "options" not in entry
    second = run(app, k, "EPSG:4526")["entries"][-1]
    assert second["optionLabels"] == ["三百米"] and second["options"] == ["300米"]
    result = run(app, k, "300米")["current"]
    assert result["query"]["source"] == 4547 and result["crs"] == 4526


@pytest.mark.parametrize(
    "text",
    [
        "60公里或80公里",
        "0米或300米",
        "半径一百二米或60公里",
        "半径300米或60公里和500米",
        "60公里或-300米",
        "300米或一百平方公里",
    ],
)
def test_K07_03_no_fallback_for_malformed_or_empty_pair(text):
    with pytest.raises(Issue):
        parse(f"学校周边{text}，统计覆盖面积", None, True)


def test_K18_03_distinct_choices_are_not_concatenated():
    pair = parse("学校周边一公里和两公里做缓冲区，统计覆盖面积。", None, True)
    assert (
        pair.action == "ask_grid" and pair.options == ("1000米", "2000米") and "radius" not in pair.query
    )
