"""Keep grid coverage, valid fraction and changed fraction on distinct denominators."""

import base64
import csv
import io
from zipfile import ZipFile

import pytest
from sa_tools.registry import execute
from test_zonal import PARAMS, pair, parcels


def sample():
    # Left side partially off-grid, pixel without a usable pair, zero change and a touch.
    return [*pair(), parcels([(-10, -20, 15, 0), (30, -10, 40, 0), (20, -10, 30, 0), (40, -20, 50, 0)])]


def test_K18_03_K01_03_partial_validity_no_data_and_measured_zero():
    reply = execute("rs.zonal", PARAMS, sample())
    zones = reply.result["zonal"]
    a, b, c, d = zones["rows"]
    assert (a["extent"], a["gridPercent"], a["validPercent"], a["changedPercent"]) == (
        "partial",
        60,
        75,
        66.666667,
    )
    assert a["nodata"] == 1 and a["area"] == 200
    assert b["validPercent"] == 0 and b["changedPercent"] is None and b["area"] is None
    assert c["changedPercent"] == 0 and c["area"] == 0 and c["validPercent"] == 100
    assert d["extent"] == "outside" and d["gridPercent"] == 0
    assert d["area"] is None and d["validPercent"] is None
    assert zones["partial"] == 1
    assert any("部分" in n and "1 个地块" in n for n in reply.notices)
    inside = zones["inside"]
    assert inside["parcelArea"] == 900 and inside["gridArea"] == 500
    assert inside["gridPercent"] == 55.555556 and inside["validPercent"] == 66.666667
    assert inside["changedPercent"] == 50
    assert inside["pixels"] + zones["outside"]["pixels"] == 8
    assert zones["outside"]["validPercent"] == 50 and zones["outside"]["changedPercent"] == 0
    assert all(
        inside[k] + zones["outside"][k] == reply.result["stats"][k]
        for k in ("stable", "increase", "decrease", "beforeInvalid", "afterInvalid", "bothInvalid")
    )


def test_K18_03_export_all_pixels_once_and_empty_cells_for_unobserved():
    result = execute("rs.zonal", PARAMS, sample()).result
    with ZipFile(io.BytesIO(base64.b64decode(result["archive"]))) as z:

        def table(name):
            return list(csv.DictReader(io.StringIO(z.read(name).decode("utf-8-sig"))))

        parcels_only = table("zonal.csv")
        rows = table("zonal_balance.csv")
        assert len(parcels_only) == 4 and len(rows) == 5
        assert [r["zone_type"] for r in rows] == ["parcel"] * 4 + ["outside"]
        assert rows[-1]["parcel_id"] == rows[-1]["parcel_area_m2"] == rows[-1]["grid_extent"] == ""
        assert float(rows[0]["grid_coverage_percent"]) == 60 and rows[0]["coverage_status"] == "observed"
        assert rows[1]["changed_area_m2"] == rows[1]["changed_percent"] == parcels_only[1]["area"] == ""
        assert float(rows[2]["changed_area_m2"]) == float(rows[2]["changed_percent"]) == 0
        assert sum(int(r["pixels"]) for r in rows) == 8
        assert sum(int(r["changed"]) for r in rows) == 2


@pytest.mark.parametrize("bounds,rounded", [((-1e-8, -10, 30, 0), 100), ((-30, -10, 1e-8, 0), 0)])
def test_K18_03_coverage_class_precedes_display_rounding(bounds, rounded):
    reply = execute("rs.zonal", PARAMS, [*pair(), parcels([bounds])])
    row = reply.result["zonal"]["rows"][0]
    assert row["extent"] == "partial" and row["gridPercent"] == rounded
