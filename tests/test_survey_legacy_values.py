"""Keep bad source positions and missing readings out of receipt-free survey results."""

from copy import deepcopy

import pytest
from sa_spec.models import Issue
from sa_tools.layer_links import check_payload
from test_peak_lookup import lookup
from test_project_audit import check
from test_survey_legacy_columns import old_survey


@pytest.mark.parametrize(
    "edit",
    [
        "json_remove(result,'$.rows[4].deltaE')",
        "json_set(result,'$.rows[4].id','000')",
        "json_set(result,'$.rows[6].outsideM',-20)",
        "json_set(result,'$.rows[4].east',500000,'$.rows[4].north',3320000)",
        "json_set(result,'$.rows[4].deltaN','4.0')",
        "json_set(result,'$.rows[0].horizontal',-1)",
    ],
)
def test_K01_05_K07_06_K18_03_invalid_plane_row_cannot_be_opened_or_queried(tmp_path, edit):
    app, key, _ = old_survey(tmp_path / "缺项.smartapp", False, edit)
    state = app.state(key, strict_result=True)
    assert state["current"] == {"version": 1, "parent": 0, "unavailable": True}
    assert check(app, key).error == "integrity"
    assert lookup(app, key, point_id="004", residual="deltaE").error == "integrity"


@pytest.mark.parametrize("spatial", [False, True])
def test_K01_05_K07_06_K18_03_legacy_survey_row_fields(tmp_path, spatial):
    app, key, first = old_survey(tmp_path / "各列.smartapp", spatial)
    record = {k: v for k, v in first.items() if k not in ("version", "parent", "dataset")}
    check_payload(record)
    for name in (
        "east",
        "north",
        "deltaE",
        "deltaN",
        "deltaH",
        "horizontal",
        "outsideM",
        *(["spatial"] if spatial else []),
    ):
        for bad in (None, True, "0", float("inf"), float("nan"), 10**400):
            changed = deepcopy(record)
            changed["rows"][1][name] = bad
            with pytest.raises(Issue, match="integrity"):
                check_payload(changed)
    for bad_id in ("", None, 3, " P1", "甲\n乙", record["rows"][0]["id"]):
        changed = deepcopy(record)
        changed["rows"][1]["id"] = bad_id
        with pytest.raises(Issue, match="integrity"):
            check_payload(changed)
    labels = ["001", "1", "Ａ", "A", "甲  乙", "甲 乙", "P1", "p1"]
    changed = deepcopy(record)
    for row, label in zip(changed["rows"], labels, strict=True):
        row["id"] = label
    check_payload(changed)
    assert app.state(key, strict_result=True)["current"] == first
