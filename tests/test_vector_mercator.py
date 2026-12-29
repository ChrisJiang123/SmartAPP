"""Coordinate extent examples from the archived vector workflow, without implicit projections."""

import math

import pytest
from pyproj import Transformer
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_crs.plane import to_geo
from sa_spec.models import File, Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_buffer_guide import layers
from test_gis import Q
from test_lineage import run
from test_web_vector_extent import EAST, LIMIT, OUTSIDE, request, web_pair


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("sign", [-1, 1])
def test_K18_03_K02_02_archived_web_to_world_mercator(tmp_path, index, sign):
    app = Service(Project(tmp_path / "墨卡托.smartapp"))
    key = app.db.create()
    for east in (OUTSIDE, LIMIT + (1 if index == 0 else -1)):
        files = web_pair(EAST)
        files[index] = web_pair(sign * east)[index]
        stopped = run(app, key, request(3395), files)
        assert not stopped["current"]
        answer = stopped["entries"][-1]["answer"]
        assert "源投影适用区域" in answer and files[index].name in answer
    valid = run(app, key, request(3395), web_pair(EAST))
    result = valid["current"]
    assert result["version"] == 1 and result["sourceCrs"] == 3857 and result["crs"] == 3395
    assert "投影变形" in valid["entries"][-1]["answer"]
    assert "投影变形" in "".join(result["notices"])
    expected = Transformer.from_crs(3857, 3395, always_xy=True).transform(EAST, 3320000)
    assert result["water"][0]["coordinates"] == list(expected)
    assert (
        execute("gis.buffer", Q | {"source": 3857, "epsg": 3395}, web_pair(sign * (LIMIT - 201))).result[
            "count"
        ]
        == 1
    )


@pytest.mark.parametrize("lon", [-179, 179])
def test_K02_02_K18_03_antimeridian_vector_sides(tmp_path, lon):
    text = "源 EPSG:4326，计算投影 EPSG:3832，学校周边做100米缓冲区，按地块统计覆盖面积。"
    app = Service(Project(tmp_path / "日界线.smartapp"))
    state = run(app, app.db.create(), text, layers(4326, lon, 10))
    result = state["current"]
    assert result["crs"] == 3832 and result["sourceCrs"] == 4326 and result["count"] == 1
    assert "投影变形" in state["entries"][-1]["answer"]
    expected = Transformer.from_crs(4326, 3832, always_xy=True).transform(lon, 10)
    assert result["water"][0]["coordinates"] == list(expected)
    assert execute("gis.buffer", Q | {"source": 4326, "epsg": 3832}, layers(4326, 20, 10)).error == "crs"


@pytest.mark.parametrize("code,east", [(3395, EAST), (3832, 3300000)])
def test_K02_02_K18_02_explicit_vector_only(code, east):
    data = layers(code, east, 3300000)
    assert execute("data.check", {}, data).result["issues"] == []
    assert execute("gis.buffer", Q, data).error
    assert execute("gis.buffer", Q | {"source": code, "epsg": code}, data).result["count"] == 1
    assert execute("gis.buffer", Q | {"source": code, "epsg": 4547}, data).error == "datum"
    assert parse(f"学校周边100米缓冲区，EPSG:{code}", None, True).action == "ask_grid"
    # These two projections are not enabled for survey readings or raster grids.
    with pytest.raises(Issue):
        to_geo(code)
    for sign in (-1, 1):
        out = layers(code, sign * math.nextafter(LIMIT, math.inf), 1000)
        assert execute("data.check", {}, out).result["issues"] == ["crs"]
        assert execute("gis.buffer", Q | {"source": code, "epsg": code}, out).error == "crs"


@pytest.mark.parametrize("code", [3395, 3832])
@pytest.mark.parametrize("field,count", [("export_coverage", 1), ("export_uncovered", 0)])
def test_K18_02_K01_03_output_geopackage_registry(code, field, count):
    pair = layers(code, 500000, 3300000)
    response = execute("gis.buffer", Q | {"source": code, "epsg": code, field: True}, pair)
    assert not response.error
    table = "coverage" if field == "export_coverage" else "uncovered"
    assert response.result[table + "Count"] == count
    file = File(name="墨卡托图层.gpkg", content=response.result["geopackage"])
    check = execute("data.gpkg_catalog", {}, [file])
    item = check.result["catalog"]["layers"][0]
    assert not item["issues"] and item["epsg"] == code
    assert item["name"] == table
