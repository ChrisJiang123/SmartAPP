"""Reconcile published area, coverage and rates with ordered input evidence."""

import pytest
from sa_tools.registry import execute
from test_change import Q, pair, single
from test_zonal import PARAMS, parcels


@pytest.mark.parametrize("zonal", [False, True])
def test_K18_03_change_rate_uses_common_pixels_only(zonal):
    files = [
        single([[1, 255, 1], [1, 255, 1]]),
        single([[21, 1, 255], [1, 255, 1]], name="后期.tif"),
    ]
    args = {**(PARAMS if zonal else Q), "threshold": 20}
    if zonal:
        files.append(parcels([(0, -20, 30, 0)]))
    report = execute("rs.zonal" if zonal else "rs.change", args, files)
    assert not report.error
    result = report.result
    assert result["metrics"] == [
        ["变化面积", 100, "m²"],
        ["有效区变化率", 33.33, "%"],
        ["有效覆盖率", 50, "%"],
    ]
    assert result["rates"] == {"changedPercent": 33.33, "validPercent": 50.0}
    assert [row["pixels"] for row in result["validity"]["rows"]] == [3, 1, 1, 1]


@pytest.mark.parametrize(
    "fault", ["order", "label", "count", "area", "fraction", "missing", "invalid", "stats", "total"]
)
@pytest.mark.parametrize("zonal", [False, True])
def test_K18_03_RS_D04_reject_consistent_csv_from_wrong_table(monkeypatch, fault, zonal):
    from sa_data import change

    original = change.change_table

    def wrong(stats, total):
        table = original(stats, total)
        rows = table["rows"]
        if fault == "order":
            rows[1], rows[2] = rows[2], rows[1]
        elif fault == "label":
            rows[0]["class"] = "beforeInvalid"
        elif fault == "count":
            rows[1]["pixels"] = True
        elif fault == "area":
            rows[2]["area_m2"] += 1
        elif fault == "fraction":
            rows[3]["grid_percent"] = 100
        elif fault == "missing":
            rows.pop()
        elif fault == "invalid":
            table["nodata"] = 0
        elif fault == "stats":
            stats["stable"] += 1
            stats["increase"] -= 1
        else:
            table["total"] += 1
        return table

    monkeypatch.setattr(change, "change_table", wrong)
    files = pair()
    if zonal:
        files.append(parcels([(0, -20, 40, 0)]))
    response = execute("rs.zonal" if zonal else "rs.change", PARAMS if zonal else Q, files)
    assert (
        response.error == "raster_review"
        and response.outcome == "projectUnchanged"
        and not response.result
    )
