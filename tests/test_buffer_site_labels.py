"""Changing radius and changing the subject are distinct operations."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_declared_buffer import school
from test_lineage import run

REQUESTS = (
    "医院周边100米做缓冲区，按地块统计覆盖面积",
    "以医院为中心做一百米缓冲，按地块统计",
    "给医院做0.1公里缓冲区",
)


def subjects(label):
    items = school()
    items[0].name = label + ".geojson"
    return items


@pytest.mark.parametrize("message", REQUESTS)
def test_K18_02_K18_03_K18_04_same_numbers_do_not_identify_the_same_subject(tmp_path, message):
    path = tmp_path / "对象名称.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    first = run(app, key, message, subjects("医院"))["current"]
    assert first and first["query"]["radius"] == 100 and first["query"]["site_label"] == "医院"
    assert first["origins"]["site_label"]["quote"] == "医院" and "医院" in first["query"]["title"]
    assert first["covered"] > 0
    app = Service(Project(path))
    second = run(app, key, "把半径改成50米")["current"]
    assert second["covered"] < first["covered"]
    assert second["origins"]["site_label"] == first["origins"]["site_label"]
    assert run(app, key, "撤销")["current"] == first


@pytest.mark.parametrize("name", ["消防站", "医院", "道路", "学校", "水源", "车站"])
def test_K18_03_K07_03_a_known_different_layer_is_not_relabelled(name):
    goal = "学校" if name != "学校" else "医院"
    plan = parse(goal + "周边100米缓冲区", None, True)
    assert execute("gis.buffer", plan.query, subjects(name)).error == "site_conflict"
    assert not execute("gis.buffer", plan.query, subjects("点位")).error


def test_K07_03_two_different_named_subjects_require_clarification():
    with pytest.raises(Issue):
        parse("医院和学校周边100米做缓冲区", None, True)
