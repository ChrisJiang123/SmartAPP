"""Use the original grid for validity and the common valid pixels for change."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_change import single
from test_legacy_change_counts import check_invalid_change, legacy
from test_lineage import run


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.rates.changedPercent',37.5)",
        "json_set(result,'$.rates.validPercent',60)",
        "json_set(result,'$.rates',null)",
        "json_remove(result,'$.rates.validPercent')",
        "json_set(result,'$.metrics[1][1]',37.5)",
        "json_set(result,'$.metrics[2][0]','有效区变化率')",
        "json_set(result,'$.metrics[0][2]','亩')",
        "json_remove(result,'$.metrics[1]')",
        "json_set(result,'$.validity.total',5)",
        "json_set(result,'$.validity.nodata',4)",
        "json_set(result,'$.validity.rows[1].class','afterInvalid')",
        "json_set(result,'$.validity.rows[1].pixels',json('true'))",
        "json_set(result,'$.validity.rows[0].grid_percent',100)",
        "json_set(result,'$.validity.rows[2].area_m2',1)",
        "json_remove(result,'$.validity.rows[3]')",
    ],
)
def test_K01_05_K07_06_K18_03_refuse_a_conflicting_rate_or_pixel_table(tmp_path, edit):
    check_invalid_change(tmp_path, edit)


@pytest.mark.parametrize(
    "edit",
    ["result", "json_remove(result,'$.metrics')", "json_remove(result,'$.metrics','$.rates')"],
)
def test_K01_05_K07_06_K18_03_rate_and_table_generations(tmp_path, edit):
    files = [
        single([[1, 255, 1], [1, 255, 1]]),
        single([[21, 1, 255], [1, 255, 1]], name="后期.tif"),
    ]
    app = Service(Project(tmp_path / "六个像元.smartapp"))
    key = app.db.create()
    first = run(app, key, "比较两期影像，第1波段，阈值20", files)["current"]
    assert first["rates"] == {"validPercent": 50, "changedPercent": 33.33}
    assert first["validity"]["rows"][1]["grid_percent"] == 16.666667
    legacy(app.db, key, 1, edit)
    current = app.state(key, strict_result=True)["current"]
    assert current["validity"] == first["validity"]
    for name in ("rates", "metrics"):
        if name in edit:
            assert name not in current
        else:
            assert current[name] == first[name]
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
