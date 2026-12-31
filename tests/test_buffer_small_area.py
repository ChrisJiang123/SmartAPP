"""Compare one fully covered rectangle with the map total, using exact binary widths."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import layer
from test_lineage import run


def narrow(width, offset=10):
    x, y = 500000 + offset, 3300000
    ring = [[x, y], [x + width, y], [x + width, y + 1], [x, y + 1], [x, y]]
    return [layer("学校", "Point", [[500000, y]]), layer("地块", "Polygon", [[ring]])]


@pytest.mark.parametrize(
    "width,unit,expected",
    [
        (1.5, "平方公里", "0.0000015"),
        (1.25, "平方公里", "0.00000125"),
        (3.5, "平方公里", "0.0000035"),
        (15.125, "平方公里", "0.000015125"),
        (125.25, "平方公里", "0.00012525"),
        (0.125, "平方公里", "0.000000125"),
        (15.125, "公顷", "0.0015125"),
        (0.125, "公顷", "0.0000125"),
        (0.125, "亩", "0.0001875"),
        (1.25, "平方米", "1.25"),
    ],
)
def test_K07_06_K18_03_a_complete_rectangle_and_its_total_agree(tmp_path, width, unit, expected):
    app = Service(Project(tmp_path / "完整覆盖.smartapp"))
    key = app.db.create()
    state = run(app, key, f"学校周边300米缓冲区，按{unit}显示", narrow(width))
    current = state["current"]
    assert current["covered"] == current["rows"][0]["covered"] == width
    assert current["displayArea"] == width * current["displayFactor"]
    assert f"覆盖面积约 {expected} {unit}。" in state["entries"][-1]["answer"]
    same = run(app, key, "地块0的覆盖面积是多少" + unit)
    assert same["current"] == current
    assert f" {expected} {unit}。" in same["entries"][-1]["answer"]


@pytest.mark.parametrize("unit", ["亩", "公顷", "平方公里"])
def test_K07_06_K18_03_zero_is_distinct_from_small_coverage(tmp_path, unit):
    app = Service(Project(tmp_path / "零覆盖.smartapp"))
    key = app.db.create()
    state = run(app, key, f"学校周边300米缓冲区，按{unit}显示", narrow(1.5, 500))
    assert state["current"]["covered"] == 0
    assert f"覆盖面积约 0 {unit}。" in state["entries"][-1]["answer"]
    assert (
        f"覆盖面积为 0 {unit}。"
        in run(app, key, "地块0的覆盖面积是多少" + unit)["entries"][-1]["answer"]
    )
