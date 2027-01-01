"""Read one named axis of a saved point, without transforming or relabelling it."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_command_phrases import UTTERANCES
from test_lineage import run
from test_project_points import project_points


def lookup(service, key, **params):
    return execute("project.points", params, [], workspace=ProjectRef(service.db.path, key))


def test_K03_01_K07_06_K18_03_coordinate_cli_matches_historic_version(tmp_path):
    path = tmp_path / "两套坐标.smartapp"
    service, key, first = project_points(path, ("001", "1"))
    second = run(service, key, "转回经纬度")["current"]
    assert first["crs"] == 4547 and second["crs"] == 4490
    assert not describe("project.points")["modifies"]
    for version, data, names in [
        (1, first, ("east", "north")),
        (2, second, ("longitude", "latitude")),
    ]:
        for axis, field in zip(names, ("east", "north"), strict=True):
            params = {"point_id": "001", "version": version, "axis": axis}
            report = lookup(service, key, **params)
            assert not report.error and report.outcome == "unchanged"
            result = report.result
            assert result["coordinate"] == {"axis": axis, "value": data["rows"][0][field]}
            assert result["point"] == data["rows"][0]
            assert result["unit"] == data["unit"] and result["crs"] == data["crs"]
            assert result["version"] == version
            code, reply = invoke(
                "project.points", "--params", json.dumps(params), "--project", str(path), "--chat", key
            )
            assert code == 0 and reply["results"][0]["result"] == result
    assert service.db.read(key)["current"] == second
    assert len(service.db.read(key)["entries"]) == 2


@pytest.mark.parametrize("command", ["crs.custom", "survey.fit", "survey.helmert"])
def test_K07_06_K18_03_use_source_map_location_not_residuals(tmp_path, command):
    service = Service(Project(tmp_path / "源坐标.smartapp"))
    key = service.db.create()
    make, words = UTTERANCES[command]
    data = run(service, key, words[0], make())["current"]
    row = data["rows"][-1]
    for axis in ("east", "north"):
        result = lookup(service, key, point_id=row["id"], axis=axis).result
        assert result["coordinate"] == {"axis": axis, "value": row[axis]}
        assert result["unit"] == "m" and result["crs"] == data["crs"]
    assert "coordinate" not in lookup(service, key, point_id=row["id"]).result


def test_K03_02_K07_06_incompatible_axes_never_convert_implicitly(tmp_path):
    app, key, first = project_points(tmp_path / "轴单位.smartapp")
    for axis in ("longitude", "latitude"):
        assert lookup(app, key, point_id="A10", axis=axis).error == "point_metre"
    assert lookup(app, key, point_id="a10", axis="north").error == "point_missing"
    assert app.db.read(key)["current"] == first
    second = run(app, key, "转回经纬度")["current"]
    for axis in ("east", "north"):
        assert lookup(app, key, point_id="A10", axis=axis).error == "point_degree"
    assert app.db.read(key)["current"] == second


@pytest.mark.parametrize(
    "params",
    [
        {"axis": "north"},
        {"axis": "east", "peak": "height"},
        {"axis": "east", "point_id": "A10", "peak": "horizontal"},
        {"axis": "x", "point_id": "A10"},
        {"axis": "height", "point_id": "A10"},
        {"axis": False, "point_id": "A10"},
    ],
)
def test_K03_02_require_one_literal_point_before_any_read(params):
    assert execute("project.points", params, []).error == "params"
