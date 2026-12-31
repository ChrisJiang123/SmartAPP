"""Two polygon files should never silently exchange the counted areas and reference."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import Q, box, files, layer
from test_lineage import run
from test_parcel_lookup import NEAR


def polygon_files(reference, region):
    return [
        layer(reference, "Polygon", [box(500000)]),
        layer(region, "Polygon", [box(500300), box(500500)]),
    ]


@pytest.mark.parametrize("command", ["gis.near", "gis.buffer", "gis.buffer_projection"])
@pytest.mark.parametrize(
    "reference,region",
    [
        ("学校", "水源保护区地块"),
        ("学校", "河东地块"),
        ("医院", "水库移民地块"),
        ("公园", "河畔宗地"),
        ("地块", "水源区地块"),
        ("plots", "river_parcels"),
    ],
)
def test_K03_02_K07_03_K18_03_a_parcel_name_is_not_a_water_reference(command, reference, region):
    inputs = polygon_files(reference, region)
    original = [item.model_dump() for item in inputs]
    options = Q if command != "gis.buffer_projection" else {"radius": 500, "source": 4490}
    for source in (inputs, inputs[::-1]):
        reply = execute(command, options, source)
        assert reply.error == "roles" and not reply.result
    assert [item.model_dump() for item in inputs] == original


@pytest.mark.parametrize("region", ["北侧地块", "西区宗地", "parcels"])
def test_K03_01_K07_06_unambiguous_area_uses_the_parcel_side(region):
    inputs = polygon_files("水源", region)
    for command in ("gis.near", "gis.buffer"):
        for source in (inputs, inputs[::-1]):
            reply = execute(command, Q, source)
            assert not reply.error and reply.result["count"] == 2
            assert reply.result["referenceFile"]["name"] == "水源.geojson"
            assert sorted(row["distance"] for row in reply.result["rows"]) == [200, 400]
            assert sum(row["area"] for row in reply.result["rows"]) == 20000


def test_K01_04_K07_03_K18_03_unresolved_polygons_keep_the_map_and_redo_position(tmp_path):
    app = Service(Project(tmp_path / "图层分工.smartapp"))
    key = app.db.create()
    old = run(app, key, NEAR, files())["current"]
    next_result = run(app, key, "改成800米")["current"]
    assert run(app, key, "撤销")["current"] == old
    for item in ["学校", "医院"]:
        problem = run(app, key, NEAR, polygon_files(item, "河东地块"))
        assert problem["current"] == old
        assert (
            "地块" in problem["entries"][-1]["answer"] and "亩" not in problem["entries"][-1]["answer"]
        )
    assert run(app, key, "重做")["current"] == next_result
