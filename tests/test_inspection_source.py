"""A parcel source requested for preflight must resume that preflight, never compute."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_zonal_preflight_chat import batch


@pytest.mark.parametrize(
    "opening",
    [
        "核对两期影像，第1层",
        "预检两期影像，第1层，地块源 EPSG:4546",
        "先看看这两张图和地块能不能一起算，第1层",
    ],
)
def test_K07_03_K18_03_inspection_waits_for_source_before_threshold(tmp_path, opening):
    path = tmp_path / "预检补答.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    waiting = run(app, key, opening, batch())
    assert not waiting["current"] and waiting["pending"]
    assert "坐标系" in waiting["entries"][-1]["answer"]
    app = Service(Project(path))
    error = run(app, key, "EPSG:4546")
    assert "不一致" in error["entries"][-1]["answer"] and error["pending"]
    for invalid in ("EPSG:45 47", "EPSG:4547 或 EPSG:4546"):
        bad = run(app, key, invalid)
        assert not bad["current"] and bad["pending"] and "parcelInspection" in bad["entries"][-1]
    info = run(Service(Project(path)), key, "地块源 EPSG:4547")
    assert not info["current"] and info["pending"]
    assert "未读取像元" in info["entries"][-1]["answer"]
    result = run(Service(Project(path)), key, "阈值5")["current"]
    assert result["zonal"]["changed"] == 2
    assert result["origins"]["band"]["turn"] == 1
    assert result["origins"]["source"]["turn"] == 5
    assert result["origins"]["threshold"]["turn"] == 6


def test_K18_03_readonly_grid_bindings_after_supplying_crs_and_new_files(tmp_path):
    app = Service(Project(tmp_path / "整幅.smartapp"))
    key = app.db.create()
    assert run(app, key, "核对两期影像网格", batch())["pending"]
    inspect = run(app, key, "EPSG:4547")
    assert not inspect["current"] and "2 个地块" in inspect["entries"][-1]["answer"]
    assert run(app, key, "第1层，阈值5")["current"]["zonal"]["changed"] == 2
    key = app.db.create()
    assert run(app, key, "核对两期影像，第1层", batch())["pending"]
    new = run(app, key, "核对两期影像，第1层", pair())
    assert "地块" not in new["entries"][-1]["answer"]
    assert "zonal" not in run(app, key, "阈值5")["current"]


def test_K18_03_missing_parcels_cannot_fall_back_to_grid_only(tmp_path):
    app = Service(Project(tmp_path / "少图层.smartapp"))
    state = run(app, app.db.create(), "看看这两张图和地块能不能一起算", pair())
    entry = state["entries"][-1]
    assert "地块" in entry["answer"] and "网格一致" not in entry["answer"]
