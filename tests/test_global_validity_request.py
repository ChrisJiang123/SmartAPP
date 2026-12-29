"""Archived validity groups split a whole grid by quality, not by parcel."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_change import pair
from test_lineage import run

REQUESTS = (
    "比较两期遥感影像，做有效性分区统计",
    "对比前后两期影像，按有效性分区统计",
    "看看两张图哪里变了，统计全图像元有效性",
)


@pytest.mark.parametrize("text", REQUESTS)
def test_K18_03_K18_04_K07_03_whole_scene_validity_after_reopening(tmp_path, text):
    path = tmp_path / "全图有效性.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, text, pair())
    assert state["pending"] and not state["current"]
    entry = state["entries"][-1]
    assert entry.get("pairPending") == {"needPairValues": True}
    assert "地块" not in entry["answer"]
    app = Service(Project(path))
    assert not run(app, key, "第1波段")["current"]
    done = run(app, key, "阈值5")["current"]
    assert "zonal" not in done and done["analysis"] == "change"
    assert [row["pixels"] for row in done["validity"]["rows"]] == [5, 1, 1, 1]
    assert done["origins"]["band"]["turn"] == 2 and done["origins"]["threshold"]["turn"] == 3
    assert run(app, key, "阈值改成6")["current"]["validity"] == done["validity"]
    assert run(app, key, "撤销")["current"] == done


@pytest.mark.parametrize("text", REQUESTS)
def test_K18_03_validity_clause_can_follow_or_precede_the_numbers(text):
    start, detail = text.split("，")
    for phrase in (text + "，第１波段，阈值５", start + "，阈值5，第1波段，" + detail):
        plan = parse(phrase, None, True)
        assert plan.action == "change" and plan.query == {"band": 1, "threshold": 5}
    first = parse(text + "，第1波段", None, True)
    assert first.action == "ask_change" and first.query == {"band": 1}


@pytest.mark.parametrize(
    "suffix",
    [
        "，按地块统计变化面积",
        "，按街道汇总",
        "，只看增加",
        "，地块源 EPSG:4547",
        "，只选西边",
        "，做有效性分区统计",
    ],
)
def test_K18_03_K07_03_never_drop_an_extra_scope(suffix):
    with pytest.raises(Issue):
        parse(REQUESTS[0] + "，第1波段，阈值5" + suffix, None, True)
