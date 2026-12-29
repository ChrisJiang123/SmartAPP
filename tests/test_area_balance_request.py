"""Accept the complete archived area balance goal, without discarding extra conditions."""

import math

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_declared_buffer import school
from test_lineage import run

GOALS = (
    "以学校为中心做 300 米缓冲区，按地块统计覆盖和未覆盖面积，并核对地块外缓冲面积。",
    "学校周边300米缓冲，逐地块统计覆盖面积与未覆盖面积，核对地块以外的缓冲区面积",
    "学校半径300米缓冲区，按地块分别计算已覆盖面积和未覆盖面积，再核对地块外的缓冲面积",
)


@pytest.mark.parametrize("message", GOALS)
def test_K18_02_K18_03_K18_04_check_both_sides_of_the_zone(tmp_path, message):
    path = tmp_path / "两个面积范围.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    query = parse(message, None, True)
    assert query.action == "buffer" and query.query["radius"] == 300
    assert query.query["side"] == "all" and query.query["site_label"] == "学校"
    initial = run(app, key, message, school())
    value = initial["current"]
    zone = 128 * 300**2 * math.sin(math.pi / 128)
    assert value["area"] == value["covered"] == 10000 and value["remaining"] == 0
    assert value["zoneArea"] == pytest.approx(zone, abs=1e-5)
    assert value["outside"] == pytest.approx(zone - 10000, abs=1e-5)
    assert initial["entries"][-1]["user"] == message
    distance = "300 米" if "300 米" in message else "300米"
    assert value["origins"]["radius"] == {"source": "user", "turn": 1, "value": 300, "quote": distance}
    assert "地块外缓冲面积" in "".join(value["areaSummary"])
    assert not value.get("geopackage")
    again = Service(Project(path))
    changed = run(again, key, "半径改为50米")["current"]
    assert changed["covered"] < 10000 and changed["remaining"] > 0 and changed["outside"] > 0
    assert run(again, key, "撤销")["current"] == value


@pytest.mark.parametrize(
    "added",
    [
        "但不算未覆盖面积",
        "并核对地块外缓冲面积大于10的",
        "只保留东侧地块",
        "并核对地块外缓冲面积再加20米",
        "按椭球面积",
    ],
)
def test_K18_03_K07_03_extra_conditions_must_not_disappear(added):
    with pytest.raises(Issue):
        parse(GOALS[0][:-1] + "，" + added, None, True)


def test_K18_03_explicit_declarations_still_require_calculation_plane():
    first = parse(GOALS[1] + "，源 EPSG:4490", None, True)
    assert first.action == "ask_grid" and first.query["source"] == 4490
    second = parse("计算投影 EPSG:4547", {"bufferRequest": first.query})
    assert second.action == "buffer" and second.query["epsg"] == 4547 and second.query["radius"] == 300
