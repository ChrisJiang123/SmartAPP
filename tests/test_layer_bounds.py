"""Coordinate errors should identify the original layer without rewriting positions."""

import pytest
from sa_agent.work import Service
from sa_spec import zh
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import Q, box, layer
from test_service import ready


def pair(east, code):
    return [
        layer("地块", "Polygon", [box(east)], code),
        layer("水源", "Point", [[38500000 if code == 4526 else 500000, 3300000]], code),
    ]


@pytest.mark.parametrize("cmd", ["gis.near", "gis.buffer"])
@pytest.mark.parametrize(
    "east,code,hint",
    [(39500000, 4526, "38"), (500000, 4526, "38"), (38500000, 4547, "省略带号")],
)
def test_K02_02_K01_03_declared_grid(cmd, east, code, hint):
    files = pair(east, code)
    original = [item.content for item in files]
    result = execute(cmd, Q, files)
    assert not result.result and result.error == "prefix"
    assert "计算投影适用区域" in zh.ERRORS[result.error]
    report = execute("data.check", {}, files)
    assert "prefix" in report.result["layers"][0]["issues"]
    for response in [result, report]:
        assert any(
            "地块.geojson" in note and f"EPSG:{code}" in note and hint in note
            for note in response.notices
        )
    assert [item.content for item in files] == original


def test_K02_02_lines_and_corrected_data(tmp_path):
    data = pair(38500000, 4526)
    river = layer("河道", "LineString", [[[38500000, 3300000], [39500000, 3300010]]], 4526)
    service = Service(Project(tmp_path / "核查.smartapp"))
    key = service.db.create()
    query = "离水源 500 米以内的地块有哪些"
    service.submit(key, query, [data[0], river])
    bad = ready(service, key)
    assert bad["current"] is None
    assert "河道.geojson" in bad["entries"][-1]["problems"][0]
    service.submit(key, query, data)
    assert ready(service, key)["current"]["count"] == 1
