"""An individual residual uses the saved signed value, even for control points."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_cli import invoke
from test_helmert import sample as spatial
from test_lineage import run
from test_peak_lookup import checked, lookup
from test_project_points import project_points

HELMERT = "拟合布尔沙七参数，位置矢量法，源 EPSG:4547，参考 EPSG:32650，椭球高"


def test_K03_01_K07_06_K18_03_per_point_cli_signed_values_and_version(tmp_path):
    path = tmp_path / "有符号读数.smartapp"
    app, key, first = checked(path)
    latest = run(app, key, HELMERT, [spatial()])["current"]
    assert latest["version"] == 2
    for label, field, expected in [
        ("check1", "deltaE", -3),
        ("check1", "deltaN", -4),
        ("check1", "horizontal", 5),
        ("check2", "deltaH", -7),
        ("check0", "deltaH", 0),
    ]:
        params = {"version": 1, "point_id": label, "residual": field}
        reply = lookup(app, key, **params)
        assert not reply.error and reply.outcome == "unchanged"
        result = reply.result
        assert result["residual"] == {"field": field, "role": "check", "value": expected}
        assert result["unit"] == "m" and result["version"] == 1
        assert result["point"]["id"] == label
        assert "peak" not in result and "coordinate" not in result
    code, output = invoke(
        "project.points", "--params", json.dumps(params), "--project", str(path), "--chat", key
    )
    assert code == 0 and output["results"][0]["result"] == result
    assert first["version"] == 1 and app.db.read(key)["current"] == latest


def test_K07_06_K18_03_spatial_checks_and_controls_keep_precision(tmp_path):
    app = Service(Project(tmp_path / "小数.smartapp"))
    key = app.db.create()
    latest = run(app, key, HELMERT, [spatial()])["current"]
    for row in latest["rows"]:
        for field in ("deltaE", "deltaN", "deltaH", "horizontal", "spatial"):
            reply = lookup(app, key, point_id=row["id"], residual=field)
            assert reply.result["residual"] == {"field": field, "role": row["role"], "value": row[field]}
            assert reply.result["point"] == {k: row[k] for k in ("id", "east", "north")}
    assert app.db.read(key)["current"] == latest


def test_K03_02_K07_06_residual_unavailable(tmp_path):
    app, key, _ = checked(tmp_path / "平面.smartapp")
    assert lookup(app, key, point_id="check1", residual="spatial").error == "point_spatial"
    assert lookup(app, key, point_id="CHECK1", residual="deltaH").error == "point_missing"
    assert "residual" not in lookup(app, key, point_id="check1").result
    other, chat, _ = project_points(tmp_path / "投影.smartapp")
    assert lookup(other, chat, point_id="A10", residual="deltaE").error == "point_survey"


@pytest.mark.parametrize(
    "params",
    [
        {"residual": "deltaH"},
        {"point_id": "P1", "residual": "height"},
        {"point_id": "P1", "axis": "east", "residual": "deltaE"},
        {"point_id": "P1", "peak": "horizontal", "residual": "deltaH"},
        {"peak": "horizontal", "residual": "deltaH"},
        {"point_id": "P1", "residual": False},
    ],
)
def test_K03_02_select_a_single_residual(params):
    assert execute("project.points", params, []).error == "params"
