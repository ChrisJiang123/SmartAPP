import json

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import Q, box, files, layer
from test_service import ready


def school():
    return [layer("学校", "Point", [[500000, 3300000]]), layer("地块", "Polygon", [box(500000)])]


@pytest.mark.parametrize(
    "unit,expected", [("亩", 15), ("平方米", 10000), ("公顷", 1), ("平方公里", 0.01)]
)
def test_K02_02_K07_03_area_unit_and_zone(unit, expected):
    payload = Q | {"source": 4547, "epsg": 4526, "area_unit": unit}
    response = execute("gis.buffer", payload, school())
    result = response.result
    assert result["crs"] == 4526 and result["sourceCrs"] == 4547
    assert result["displayArea"] == pytest.approx(expected)
    assert result["displayUnit"] == unit and result["covered"] == pytest.approx(10000)
    assert result["water"][0]["coordinates"][0] == pytest.approx(38500000)


def test_K07_03_clarify_keep_parameters_across_reopen(tmp_path):
    path = tmp_path / "学校.smartapp"
    svc = Service(Project(path))
    key = svc.db.create()
    svc.submit(key, "学校附近半公里缓冲，面积按公顷显示，源 EPSG:4547", school())
    state = ready(svc, key)
    assert state["pending"] and "计算投影" in state["entries"][-1]["answer"]
    svc = Service(Project(path))
    svc.submit(key, "EPSG:4490", [])
    assert ready(svc, key)["pending"]
    svc.submit(key, "EPSG:4526", [])
    done = ready(svc, key)
    assert done["current"]["query"]["radius"] == 500
    assert "1 公顷" in done["entries"][-1]["answer"]
    svc.submit(key, "改成50米", [])
    changed = ready(svc, key)
    assert changed["current"]["crs"] == 4526 and changed["current"]["displayArea"] < 1
    svc.submit(key, "把图名改成学校范围", [])
    assert ready(svc, key)["current"]["query"]["source"] == 4547


def test_K07_03_missing_and_conflicting_distances(tmp_path):
    for radius in ("15", "15米或25米"):
        svc = Service(Project(tmp_path / (radius + ".smartapp")))
        key = svc.db.create()
        svc.submit(key, "学校周边" + radius + "，统计覆盖面积，源EPSG:4547，目标投影EPSG:4547", school())
        assert "距离和单位" in ready(svc, key)["entries"][-1]["answer"]
        svc.submit(key, "25米", [])
        assert ready(svc, key)["current"]["query"]["radius"] == 25


def test_K07_03_shared_projection_and_undeclared_geojson():
    data = school()
    for f in data:
        obj = json.loads(f.content)
        del obj["crs"]
        f.content = json.dumps(obj)
    plan = parse("按 EPSG:4547 做 150 米缓冲区", None, True)
    assert plan.query["source"] == plan.query["epsg"] == 4547
    assert execute("gis.buffer", plan.query, data).result["covered"] == 10000
    assert all("crs" not in json.loads(f.content) for f in data)
    wrong = plan.query | {"source": 4490}
    assert execute("gis.buffer", wrong, school()).error == "source_conflict"
    assert execute("gis.buffer", plan.query | {"epsg": 4490}, school()).error == "metric_required"
    assert execute("gis.buffer", plan.query | {"site_label": "学校"}, files()).error == "site_conflict"


@pytest.mark.parametrize(
    "text",
    [
        "源EPSG:4490，计算EPSG:4547，目标EPSG:4546，学校周围50米缓冲",
        "源EPSG:4490，计算EPSG:4490，做100米缓冲",
        "学校周边5公里缓冲，源EPSG:999999，计算EPSG:4547",
        "车站周边30米缓冲，源EPSG:4547，目标EPSG:4547，按地块筛选面积大于5亩",
        "源EPSG:4547，目标EPSG:4547，水源半径-10米缓冲区",
    ],
)
def test_K07_03_declarations_are_not_dropped(text):
    with pytest.raises(Issue):
        parse(text, None, True)
