"""Check the requested band before asking for other information."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import pair
from test_lineage import run
from test_pair_grid import misaligned
from test_raster_memory import plane
from test_zonal import parcels


@pytest.mark.parametrize("zonal", [False, True])
@pytest.mark.parametrize("broken", ["range", "grid"])
def test_K18_03_K07_03_invalid_comparison_precedes_missing_threshold(tmp_path, zonal, broken):
    app = Service(Project(tmp_path / "先检查.smartapp"))
    k = app.db.create()
    images = pair() if broken == "range" else misaligned()
    band = 33 if broken == "range" else 1
    files = images + ([parcels([(0, -20, 10, 0)])] if zonal else [])
    tail = "，按地块统计变化面积" if zonal else "，统计变化面积"
    verdict = execute("rs.check_pair", {"band": band}, images)
    state = run(app, k, f"比较两期遥感影像，第{band}波段" + tail, files)
    row = state["entries"][-1]
    assert not state["current"] and not row.get("pairPending")
    assert "阈值取多少" not in row["answer"] and "源坐标系" not in row["answer"]
    if broken == "range":
        assert "层号" in row["answer"] and state["pending"]
        assert not run(app, k, "阈值5")["current"]
        assert run(
            app, k, "比较两期影像，第1波段，阈值5" + tail + ("，地块源EPSG:4547" if zonal else "")
        )["current"]
    else:
        assert row["problems"] == verdict.notices


@pytest.mark.parametrize("zonal", [False, True])
def test_K18_03_K07_03_band_33_is_valid_only_when_present(tmp_path, zonal):
    app = Service(Project(tmp_path / "多层.smartapp"))
    k = app.db.create()
    images = [plane(12, 9, 33, i) for i in (0, 6)]
    files = images + ([parcels([(0, -8, 4, 0)])] if zonal else [])
    tail = "，按地块统计变化面积，地块源EPSG:4547" if zonal else "，统计变化面积"
    state = run(app, k, "比较两期遥感影像，第33波段" + tail, files)
    first = state["entries"][-1]
    assert "阈值取多少" in first["answer"] and not state["current"]
    report = execute("rs.check_pair", {"band": 33}, images)
    assert first["notices"] == report.notices and len(first["steps"]) == 2
    result = run(app, k, "阈值5")["current"]
    assert result["query"]["band"] == 33 and result["count"] == 108
    if zonal:
        assert result["zonal"]["inside"]["area"] == 32
