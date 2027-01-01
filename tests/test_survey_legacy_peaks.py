"""Cross-check only aggregates guaranteed to have the exact saved row values."""

from copy import deepcopy

import pytest
from sa_spec.models import Issue
from sa_tools.layer_links import check_payload
from test_peak_lookup import lookup
from test_project_audit import check
from test_survey_legacy_columns import old_survey


@pytest.mark.parametrize(
    "spatial,edit",
    [
        (False, "json_set(result,'$.stats.maxCheckHeight',123.0)"),
        (False, "json_set(result,'$.stats.maxCheckHeight',json('false'))"),
        (True, "json_set(result,'$.stats.maxCheckSpatial',123.0)"),
        (False, "json_set(result,'$.stats.maxCheckSpatial',0)"),
        (False, "json_set(result,'$.stats.maxOutside',0)"),
        (False, "json_set(result,'$.rows[6].outsideM',0,'$.stats.maxOutside',0)"),
        (True, "json_set(result,'$.rows[0].outsideM',1)"),
        (False, "json_set(result,'$.rows[5].outsideM',1)"),
        (False, "json_set(result,'$.rows[7].outsideM',1)"),
        (True, "json_set(result,'$.stats.checkSpatial',-1)"),
        (True, "json_set(result,'$.stats.controlHeight','0')"),
        (False, "json_set(result,'$.stats.maxCheckHorizontal',-1)"),
    ],
)
def test_K01_05_K02_04_K18_03_invalid_survey_summary_hidden(tmp_path, spatial, edit):
    app, key, _ = old_survey(tmp_path / "核对外推.smartapp", spatial, edit)
    assert app.state(key, strict_result=True)["current"].get("unavailable")
    assert check(app, key).error == "integrity"


@pytest.mark.parametrize("spatial", [True, False])
def test_K02_04_K18_03_absolute_heights_ignore_controls(tmp_path, spatial):
    _, _, first = old_survey(tmp_path / "控制点不作检查点.smartapp", spatial)
    data = deepcopy({k: v for k, v in first.items() if k not in ("version", "parent", "dataset")})
    data["rows"][0]["deltaH"] = 999.0
    data["rows"][5]["deltaH"] = -5.0
    data["rows"][6]["deltaH"] = 4.0
    data["stats"]["maxCheckHeight"] = 5.0
    check_payload(data)
    for incorrect in (4.0, 999.0, -5.0):
        data["stats"]["maxCheckHeight"] = incorrect
        with pytest.raises(Issue, match="integrity"):
            check_payload(data)


@pytest.mark.parametrize("spatial", [True, False])
def test_K01_05_K07_06_earlier_tables_before_peak_summaries(tmp_path, spatial):
    app, key, _ = old_survey(
        tmp_path / "早期统计.smartapp",
        spatial,
        "json_remove(result,'$.stats.maxCheckHeight','$.stats.maxCheckHorizontal','$.stats.maxCheckSpatial')",
    )
    first = app.state(key, strict_result=True)["current"]
    assert first["analysis"] == "survey" and not check(app, key).error
    metric = "spatial" if spatial else "horizontal"
    row = first["rows"][5]
    answer = lookup(app, key, point_id=row["id"], residual=metric)
    assert answer.result["residual"]["value"] == row[metric]
    peak = lookup(app, key, peak=metric)
    assert peak.result["peak"]["magnitude"] == max(
        r[metric] for r in first["rows"] if r["role"] == "check"
    )
