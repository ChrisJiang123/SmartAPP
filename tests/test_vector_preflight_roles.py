"""Run the archived coordinate-extent cases through read-only vector commands."""

import json

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_extent_recheck import undeclared
from test_gis import layer
from test_lineage import run
from test_web_vector_extent import EAST, LIMIT, OUTSIDE, web_pair


@pytest.mark.parametrize(("target", "role"), [(3857, "计算"), (3395, "源")])
@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("sign", [-1, 1])
def test_K02_02_K18_03_vector_precheck_tests_every_vertex(target, role, index, sign):
    params = {"source": 3857, "epsg": target}
    good = undeclared(sign * (LIMIT - 201))[index]
    original = good.model_dump()
    reply = execute("data.check", params, [good])
    assert reply.outcome == "unchanged" and not reply.error and not reply.result["issues"]
    info = reply.result["layers"][0]
    assert info["count"] == 1 and not info["assumed"] and info["crs"] == 3857
    assert info["calculationCrs"] == target and len(info["calculationBounds"]) == 4
    assert (info["calculationBounds"] == info["bounds"]) == (target == 3857)
    assert good.model_dump() == original
    for east in (OUTSIDE, LIMIT - 1 if index else LIMIT + 1):
        bad = undeclared(sign * east)[index]
        checked = execute("data.check", params, [bad])
        assert checked.result["issues"] == ["web_extent"]
        item = checked.result["layers"][0]
        assert role + "投影适用区域" in item["detail"] and bad.name in item["detail"]
        assert "calculationBounds" not in item


@pytest.mark.parametrize("sign", [-1, 1])
def test_K02_02_K01_03_literal_mercator_limit_and_date_line(sign):
    point = layer("点", "Point", [[sign * LIMIT, 0]], 3857)
    checked = execute("data.check", {"source": 3857, "epsg": 3857}, [point])
    assert checked.result["layers"][0]["bounds"] == [sign * LIMIT, 0, sign * LIMIT, 0]
    coast = layer("站", "Point", [[sign * 179, 10]], 4326)
    checked = execute("data.check", {"source": 4326, "epsg": 3832}, [coast])
    info = checked.result["layers"][0]
    assert not checked.result["issues"] and info["count"] == 1 and info["crs"] == 4326
    assert info["bounds"] == [sign * 179, 10, sign * 179, 10] and info["calculationCrs"] == 3832


@pytest.mark.parametrize(
    "text",
    [
        "检查数据，源 EPSG:3857，计算投影 EPSG:3395",
        "请预检，计算投影 EPSG:3395，源 EPSG:3857",
        "核对图层，源ＥＰＳＧ：３８５７，目标投影 EPSG:3395",
    ],
)
def test_K18_02_K18_03_check_does_not_create_a_version_or_change_source(tmp_path, text):
    path = tmp_path / "投影检查.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    values = undeclared(EAST)
    before = [f.model_dump() for f in values]
    checked = run(app, key, text, values)
    assert not checked["current"] and checked["pending"]
    last = checked["entries"][-1]
    assert "EPSG:3857" in last["answer"] and "EPSG:3395" in last["answer"]
    assert [item["crs"] for item in last["inspection"]] == [3857, 3857]
    assert [f.model_dump() for f in values] == before
    again = run(Service(Project(path)), key, "预检，源 EPSG:3857")
    assert again["pending"] == checked["pending"] and not again["current"]
    assert all("calculationCrs" not in i for i in again["entries"][-1]["inspection"])


@pytest.mark.parametrize(
    "ending",
    [
        "计算投影 EPSG:3857",
        "EPSG:3857",
        "源 EPSG:3857，EPSG:3395",
        "源 EPSG:3857，源 EPSG:3857",
        "源 EPSG:3857 或 3395",
        "源 EPSG:3857，顺便计算覆盖面积",
    ],
)
def test_K02_02_K18_03_no_silent_role_assumption(ending):
    with pytest.raises(Issue):
        parse("检查数据，" + ending, None, True)


def test_K02_02_K18_03_original_crs_cannot_be_reassigned():
    files = web_pair(EAST)
    for command in ("data.check", "data.parcel_check"):
        data = execute(command, {"source": 3395}, files[1:])
        assert (data.error or data.result["issues"][0]) == "source_conflict"
        assert execute(command, {"epsg": 3395}, files[1:]).error == "params"
    assert execute("data.check", {"source": False}, files).error == "params"
    assert json.loads(files[0].content)["crs"]["properties"]["name"] == "EPSG:3857"
    projected = execute("data.parcel_check", {"source": 3857, "epsg": 3395}, undeclared(EAST)[1:])
    assert not projected.error and projected.result["layers"][0]["calculationCrs"] == 3395


def test_K02_02_K18_03_target_extent_failure_still_reports_input(tmp_path):
    files = [layer("站", "Point", [[114, 30]], 4490)]
    q = {"source": 4490, "epsg": 4548}
    result = execute("data.check", q, files)
    info = result.result["layers"][0]
    assert info["bounds"] == [114, 30, 114, 30] and info["issues"] == ["crs"]
    assert "计算投影 EPSG:4548" in info["detail"] and "calculationBounds" not in info
    app = Service(Project(tmp_path / "投影越界.smartapp"))
    key = app.db.create()
    stopped = run(app, key, "源 EPSG:4490，计算投影 EPSG:4548，预检图层", files)
    assert "计算投影 EPSG:4548" in stopped["entries"][-1]["answer"]
    again = run(app, key, "预检，源 EPSG:4490，计算投影 EPSG:4547")
    after = again["entries"][-1]["inspection"][0]
    assert after["bounds"] == info["bounds"] and after["calculationCrs"] == 4547
    assert not after["issues"] and not again["current"]


def test_K03_01_K02_02_explicit_projection_checks_are_read_only():
    from sa_tools.registry import describe
    from test_change import pair

    for name in ("data.check", "data.parcel_check"):
        cmd = describe(name)
        assert not cmd["modifies"] and "源" in cmd["schema"]["properties"]["epsg"]["description"]
    data = web_pair(EAST)
    for q, code in (
        ({"source": 3857, "epsg": 4326}, "metric_required"),
        ({"source": 3857, "epsg": 4547}, "datum"),
    ):
        checked = execute("data.check", q, data)
        assert checked.result["issues"] == [code]
    assert execute("data.check", {"source": 3857}, pair()[:1]).error == "check_vector_only"
    with pytest.raises(Issue, match="crs"):
        parse("检查数据，源 EPSG:999999", None, True)
