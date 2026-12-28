import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_gis import box, files, layer
from test_service import ready


def test_K01_02_readonly():
    data = files()
    original = [f.content for f in data]
    result = execute("data.check", {}, data)
    assert result.outcome == "unchanged" and not result.error
    assert result.result["issues"] == []
    assert result.result["layers"][1]["count"] == 3
    assert result.result["layers"][1]["bounds"] == [499000, 3300000, 500800, 3300100]
    assert not describe("data.check")["modifies"]
    assert [f.content for f in data] == original
    assert execute("data.check", {"overwrite": True}, data).error == "params"


def test_K01_03_all_detected():
    data = layer("地块", "Polygon", [box(500000), box(500010)])
    obj = json.loads(data.content)
    obj["features"][1]["id"] = "0"
    obj["features"][0]["properties"]["用途"] = None
    data.content = json.dumps(obj)
    result = execute("data.check", {}, [data])
    assert {"overlap", "duplicate", "nulls", "fields"} == set(result.result["issues"])
    assert execute("gis.near", {}, [data]).error == "params"


@pytest.mark.parametrize("epsg,east", [(999999, 114), (4490, 250), (4547, 38500000)])
def test_K02_02_K07_03_early_crs(epsg, east):
    result = execute("data.check", {}, [layer("点", "Point", [[east, 30]], epsg)])
    assert "crs" in result.result["issues"]


@pytest.mark.parametrize("text", ["这份数据有什么问题", "检查一下这份数据", "数据体检"])
def test_K18_04_inspect_then_use(tmp_path, text):
    svc = Service(Project(tmp_path / "项目.smartapp"))
    key = svc.db.create()
    svc.submit(key, text, files())
    first = ready(svc, key)
    assert first["pending"] and "未发现" in first["entries"][-1]["answer"]
    assert first["current"] is None
    svc.submit(key, "查水源500米以内的地块", [])
    assert ready(svc, key)["current"]["count"] == 1
