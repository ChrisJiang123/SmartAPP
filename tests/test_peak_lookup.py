"""A square and exact translation separate position, role and residual magnitude."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_command_phrases import UTTERANCES
from test_csv_points import table
from test_helmert import points as spatial_points
from test_lineage import run
from test_project_points import project_points
from test_survey_distribution import synthetic

FIT = "求四参数，EPSG:4547，椭球高"
SQUARE = [(0, 0), (64, 0), (64, 64), (0, 64)]
OFFSETS = {1: (3, 4, 0), 2: (0, 0, 7), 3: (0, 3, 1)}


def checked(path, offsets=None):
    # The fit is a pure translation. A (3,4) offset has length 5 and the
    # signed residual for a reference height increased by 7 is -7.
    app = Service(Project(path))
    key = app.db.create()
    data = synthetic(controls=SQUARE, offsets=OFFSETS if offsets is None else offsets)
    state = run(app, key, FIT, [data])
    assert state["current"]["version"] == 1
    return app, key, state["current"]


def lookup(app, key, **params):
    return execute("project.points", params, [], workspace=ProjectRef(app.db.path, key))


@pytest.mark.parametrize(
    "metric,name,magnitude,value,east,north",
    [
        ("horizontal", "check1", 5, 5, 500030, 3320060),
        ("height", "check2", 7, -7, 500103, 3320040),
    ],
)
def test_K03_06_K02_04_K07_06_largest_residual_is_a_readonly_lookup(
    tmp_path, metric, name, magnitude, value, east, north
):
    app, key, first = checked(tmp_path / "复测.smartapp")
    reply = lookup(app, key, peak=metric)
    assert not reply.error and reply.outcome == "unchanged"
    assert reply.result["peak"] == {
        "metric": metric,
        "magnitude": magnitude,
        "count": 1,
        "ids": [name],
        "value": value,
    }
    assert reply.result["point"] == {"id": name, "east": east, "north": north}
    assert reply.result["version"] == 1 and reply.result["crs"] == 4547
    code, output = invoke(
        "project.points",
        "--params",
        json.dumps({"version": 1, "peak": metric}),
        "--project",
        str(app.db.path.parent),
        "--chat",
        key,
    )
    assert code == 0 and output["results"][0]["result"] == reply.result
    assert app.db.read(key)["current"] == first
    assert "peak" not in lookup(app, key, point_id=name).result
    assert "peak" not in lookup(app, key).result


@pytest.mark.parametrize(
    "metric,offsets,magnitude,ids",
    [
        ("height", {1: (0, 0, -7), 2: (0, 0, 7)}, 7, ["check1", "check2"]),
        ("horizontal", {1: (3, 4, 0), 3: (-4, 3, 0)}, 5, ["check1", "check3"]),
        ("height", {}, 0, ["check0", "check1", "check2", "check3"]),
        ("horizontal", {}, 0, ["check0", "check1", "check2", "check3"]),
    ],
)
def test_K02_04_K07_06_ties_do_not_select_an_arbitrary_point(tmp_path, metric, offsets, magnitude, ids):
    app, key, _ = checked(tmp_path / "并列.smartapp", offsets)
    reply = lookup(app, key, peak=metric)
    assert not reply.error
    assert reply.result["peak"] == {
        "metric": metric,
        "magnitude": magnitude,
        "count": len(ids),
        "ids": ids[:3],
    }
    assert "point" not in reply.result


def test_K02_04_K07_06_geocentric_residual_requires_spatial_fit(tmp_path):
    app, key, first = checked(tmp_path / "平面.smartapp")
    assert lookup(app, key, peak="spatial").error == "point_spatial"
    assert app.db.read(key)["current"] == first
    other, chat, mapped = project_points(tmp_path / "转换.smartapp")
    assert lookup(other, chat, peak="horizontal").error == "point_survey"
    assert other.db.read(chat)["current"] == mapped


@pytest.mark.parametrize(
    "params",
    [
        {"peak": "height", "point_id": "check2"},
        {"peak": True},
        {"peak": "accuracy"},
        {"peak": "control"},
    ],
)
def test_K03_01_K03_02_peak_is_exclusive_and_typed(params):
    assert not describe("project.points")["modifies"]
    assert execute("project.points", params, []).error == "params"


def displaced():
    # Only P6 gets a larger reference height. Changing a check point cannot
    # change the transform fitted to P0 through P3.
    rows = spatial_points().splitlines()
    row = rows[7].split(",")
    assert row[:2] == ["P6", "check"]
    row[-1] = str(float(row[-1]) + 10)
    rows[7] = ",".join(row)
    return table("\n".join(rows) + "\n")


def test_K02_04_K07_06_spatial_peak_uses_source_map_position(tmp_path):
    app = Service(Project(tmp_path / "空间.smartapp"))
    key = app.db.create()
    query = UTTERANCES["survey.helmert"][1][0]
    first = run(app, key, query, [displaced()])["current"]
    peak = lookup(app, key, peak="spatial").result
    assert peak["peak"]["ids"] == ["P6"] and peak["peak"]["count"] == 1
    assert peak["point"] == {"id": "P6", "east": 595000, "north": 3420000}
    assert peak["peak"]["magnitude"] == first["stats"]["maxCheckSpatial"]
    assert first["query"]["target_epsg"] == 32650 and peak["crs"] == 4547
