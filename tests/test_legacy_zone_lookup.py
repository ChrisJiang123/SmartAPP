"""The first zonal table stored zero as a placeholder for unobserved cells."""

from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_legacy_zone_rows import unstamped
from test_legacy_zone_totals import original_layout
from test_lineage import run
from test_parcel_lookup import parcel
from test_zonal_lookup import zone_map


@pytest.mark.parametrize("drawings", [False, True])
def test_K01_05_K03_01_K07_06_K11_03_original_placeholder_has_no_measured_area(tmp_path, drawings):
    path = tmp_path / "缺测与零.smartapp"
    app, key, _ = zone_map(path)
    archive = app.db.raster(key, 1, archive=True)
    body = unstamped(app, key, lambda z: original_layout(z, drawings=drawings))
    current = app.state(key, strict_result=True)["current"]
    rows = current["zonal"]["rows"]
    assert rows[0]["area"] == rows[2]["area"] == 0
    assert [rows[i]["valid"] for i in (0, 2)] == [0, 1]

    for name, expected, phrase in [
        ("0", None, "没有有效像元"),
        ("1", None, "没有像元中心"),
        ("2", 0, "变化面积为 0"),
        ("3", None, "边界"),
        ("4", None, "影像范围外"),
        ("5", 100, "变化面积为 100"),
    ]:
        lookup = parcel(app, key, parcel_id=name, change_only=True)
        assert not lookup.error and lookup.result["zone"]["area"] == expected
        assert lookup.result["mapped"] is (drawings and name != "4")
        response = run(app, key, f"地块{name}的变化面积是多少")
        entry = response["entries"][-1]
        assert response["current"] == current and phrase in entry["answer"]
        assert entry["parcelLookup"]["zone"]["area"] == expected
        if expected is None:
            assert "变化面积为 0" not in entry["answer"]
    reopened = Service(Project(path))
    assert reopened.db.raster(key, 1, archive=True) == archive
    assert reopened.state(key, strict_result=True)["current"] == current
    with closing(reopened.db.connect()) as db:
        assert (
            db.execute("SELECT result FROM versions WHERE chat=? AND num=1", (key,)).fetchone()[0]
            == body
        )
