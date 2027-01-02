"""The right NDVI statistics are insufficient if the map moved to another grid."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_legacy_index_range import invalid_index, old_index
from test_lineage import run
from test_strip_grid import scaled


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.crs',4548)",
        "json_set(result,'$.crs',4547.0)",
        "json_remove(result,'$.crs')",
        "json_set(result,'$.extent[0]',501000,'$.extent[2]',501020)",
        "json_set(result,'$.extent[1]',3321980,'$.extent[3]',3322000)",
        "json_set(result,'$.extent[2]',500020.00000001)",
        "json_set(result,'$.extent[3]',json('true'))",
        "json_remove(result,'$.extent[3]')",
        "json_set(json_remove(result,'$.pixelReport','$.validity'),'$.pixelArea',1)",
    ],
)
def test_K01_05_K07_06_K18_03_legacy_map_must_use_saved_footprint(tmp_path, edit):
    invalid_index(tmp_path, edit)


def test_K01_05_K07_06_K18_03_use_original_cell_sizes_before_subtracting_coordinates(tmp_path):
    service = Service(Project(tmp_path / "长方像元.smartapp"))
    key = service.db.create()
    original = run(service, key, "求NDVI", [scaled(0.1, 0.3)])["current"]
    assert original["extent"] == [500000.0, 3320999.4, 500000.2, 3321000.0]
    west, south, east, north = original["extent"]
    assert original["pixelArea"] == 0.1 * 0.3 != (east - west) * (north - south) / 4
    image = service.db.raster(key, 1)
    old_index(service.db, key, 1, "json_remove(result,'$.pixelReport','$.validity','$.readback')")
    restored = service.state(key, strict_result=True)["current"]
    assert restored["extent"] == original["extent"]
    assert restored["crs"] == 4547 and restored["pixelArea"] == original["pixelArea"]
    assert service.db.raster(key, 1) == image
