"""Regions partition pixels once, including shared centres and the outside row."""

import json

import pytest
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_legacy_zone_rows import check_broken, unstamped
from test_parcel_lookup import parcel
from test_zonal_lookup import zone_map


def original_layout(zones, *, drawings):
    for key in ("inside", "partial"):
        zones.pop(key)
    if not drawings:
        zones.pop("parcels")
    for row in [*zones["rows"], zones["outside"]]:
        for key in ("extent", "gridPercent", "nodata", "validPercent", "changedPercent"):
            row.pop(key, None)
        if not row["valid"]:
            row["area"] = 0.0


@pytest.mark.parametrize(
    "fault",
    [
        "duplicate",
        "unknown_outline",
        "missing_outline",
        "inside",
        "outside",
        "missing",
        "shared",
        "unobserved",
        "partial",
        "changed",
        "ratio",
        "missing_inside",
        "added_outside",
    ],
)
def test_K01_05_K07_06_K18_03_reconcile_grid_and_outline_totals(tmp_path, fault):
    def update(data):
        if fault == "duplicate":
            data["rows"][1]["id"] = data["rows"][0]["id"]
        elif fault == "unknown_outline":
            data["parcels"][0]["id"] = "不存在"
        elif fault == "missing_outline":
            data["parcels"].pop()
        elif fault in ("inside", "outside"):
            data[fault]["area"] += 1
        elif fault == "ratio":
            data["inside"]["gridPercent"] = 100
        elif fault == "missing_inside":
            data.pop("inside")
        elif fault == "added_outside":
            # Keep the outside row internally consistent and change only
            # the classification. It now disagrees with the original grid.
            data["outside"].update(increase=0, decrease=1)
        elif fault == "missing":
            data["rows"].pop()
        else:
            data[fault] += 1

    check_broken(tmp_path / "分区合计.smartapp", update)


@pytest.mark.parametrize("drawings", [False, True])
def test_K01_05_K07_06_K18_03_keep_first_generation_tables(tmp_path, drawings):
    app, key, _ = zone_map(tmp_path / "原始分区表.smartapp")
    body = unstamped(app, key, lambda z: original_layout(z, drawings=drawings))
    current = app.state(key, strict_result=True)["current"]
    assert current["zonal"] == json.loads(body)["zonal"]
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
    lookup = parcel(app, key, parcel_id="5", change_only=True)
    assert lookup.result["mapped"] is drawings and lookup.result["zone"]["area"] == 100
