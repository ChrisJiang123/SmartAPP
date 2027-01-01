"""A plane classification and a space classification are separate observations."""

import base64

import pytest
from sa_agent.work import Service
from sa_spec.models import File, Issue
from sa_tools.project import Project
from test_helmert import points
from test_lineage import run
from test_project_audit import check
from test_survey_legacy_columns import old_survey


@pytest.mark.parametrize(
    ("space", "edit"),
    [
        (False, "json_set(result,'$.stats.controls',5)"),
        (False, "json_set(result,'$.stats.checks',5)"),
        (False, "json_set(result,'$.rows[0].role','check')"),
        (False, "json_set(result,'$.rows[4].position','control')"),
        (False, "json_set(result,'$.rows[0].position','inside')"),
        (False, "json_set(result,'$.rows[4].position','unknown')"),
        (False, "json_set(result,'$.stats.inside',0)"),
        (False, "json_set(result,'$.stats.boundary',0)"),
        (False, "json_set(result,'$.stats.outside',json('true'))"),
        (True, "json_set(result,'$.stats.spaceOutside',0)"),
        (True, "json_set(result,'$.rows[4].spacePosition','flat')"),
        (True, "json_set(result,'$.rows[0].spacePosition','inside')"),
        (True, "json_set(result,'$.stats.spaceOutside',null)"),
        (True, "json_set(result,'$.stats.outside',4)"),
    ],
)
def test_K01_05_K02_04_K18_03_role_or_total_contradicts_measurements(tmp_path, space, edit):
    app, key, _ = old_survey(tmp_path / "位置核对.smartapp", space, edit)
    assert check(app, key).error == "integrity"
    assert app.state(key, strict_result=True)["current"]["unavailable"]
    with pytest.raises(Issue):
        app.db.read(key, 1, review=True)


def test_K02_04_K18_03_flat_does_not_mean_zero_outside(tmp_path):
    rows = points().splitlines()
    del rows[4]
    doc = File(name="三控制点.csv", content=base64.b64encode("\n".join(rows).encode()).decode())
    path = tmp_path / "不能围成体.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, "拟合布尔沙七参数，位置矢量法，源EPSG:4547，参考EPSG:32650，椭球高", [doc])
    first = state["current"]
    assert first["stats"]["spaceOutside"] is None
    assert [r["spacePosition"] for r in first["rows"]] == ["control"] * 3 + ["flat"] * 4
    again = Service(Project(path))
    assert again.state(key, strict_result=True)["current"] == first and not check(again, key).error


def test_K01_05_K02_04_previous_maps_without_hull_summary_stay_readable(tmp_path):
    edit = "json_remove(result,'$.stats.inside','$.stats.boundary','$.stats.hullArea')"
    app, key, _ = old_survey(tmp_path / "没有面积摘要.smartapp", False, edit)
    assert app.state(key, strict_result=True)["current"]["stats"]["outside"] == 1
    assert not check(app, key).error
