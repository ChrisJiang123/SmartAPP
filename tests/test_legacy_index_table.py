"""Six classes are reported over the entire original scene, including invalid cells."""

import math

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_legacy_index_range import invalid_index, old_index
from test_lineage import run
from test_ndvi import scene


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.validity.total',400)",
        "json_set(result,'$.validity.nodata',2)",
        "json_set(result,'$.validity.rows[0].pixels',3)",
        "json_set(result,'$.validity.rows[0].area_m2',4)",
        "json_set(result,'$.validity.rows[1].class','nirInvalid')",
        "json_set(result,'$.validity.rows[2].pixels',json('false'))",
        "json_set(result,'$.validity.rows[3].grid_percent',5)",
        "json_remove(result,'$.validity.rows[5]')",
        "json_set(result,'$.pixelReport[0][1]',400)",
        "json_set(result,'$.pixelReport[1][2]',10)",
        "json_set(result,'$.pixelReport[2][0]','有效')",
        "json_remove(result,'$.pixelReport[3]')",
        "json_set(result,'$.pixelReport',null)",
    ],
)
def test_K01_05_K07_06_K18_03_do_not_reuse_conflicting_index_rows(tmp_path, edit):
    invalid_index(tmp_path, edit)


@pytest.mark.parametrize("edit", ["result", "json_remove(result,'$.pixelReport')"])
def test_K01_05_K07_06_K18_03_keep_a_legacy_validity_table_without_captions(tmp_path, edit):
    files = [
        scene(
            red=[[1, -99, 1], [-99, 0, 1]],
            nir=[[3, 2, -99], [-99, 0, 3]],
        )
    ]
    app = Service(Project(tmp_path / "六类像元.smartapp"))
    key = app.db.create()
    current = run(app, key, "求NDVI", files)["current"]
    rows = current["validity"]["rows"]
    assert [r["pixels"] for r in rows] == [2, 1, 1, 1, 1, 0]
    assert [r["area_m2"] for r in rows] == [200, 100, 100, 100, 100, 0]
    assert [r["grid_percent"] for r in rows] == [33.3333, 16.6667, 16.6667, 16.6667, 16.6667, 0]
    old_index(app.db, key, 1, edit)
    earlier = app.state(key, strict_result=True)["current"]
    assert earlier["validity"] == current["validity"]
    if edit == "result":
        assert earlier["pixelReport"] == current["pixelReport"]
    else:
        assert "pixelReport" not in earlier
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error


def test_K01_05_K07_06_K18_03_zero_and_unstable_denominators_survive_reopen(tmp_path):
    app = Service(Project(tmp_path / "分母.smartapp"))
    key = app.db.create()
    source = scene(
        red=[[1, -99, 1], [-99, 0, 1]],
        nir=[[3, 2, -99], [-99, 0, math.nextafter(-1.0, 0.0)]],
    )
    first = run(app, key, "求NDVI", [source])["current"]
    old_index(app.db, key, 1, "result")
    current = app.state(key, strict_result=True)["current"]
    assert current == first
    assert current["stats"]["valid"] == current["stats"]["unstable"] == current["stats"]["zero"] == 1
    assert [line[1:] for line in current["pixelReport"]] == [[1, 16.6667]] * 6
