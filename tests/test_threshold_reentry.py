"""An old rounded threshold must not be quietly reused after a restart."""

import pytest
from sa_agent.work import Service
from sa_tools.project import ChatPosition, Project
from test_change import pair
from test_lineage import run
from test_project_audit import check
from test_recorded_threshold import LONG, earlier
from test_zonal import parcels


@pytest.mark.parametrize("zonal", [False, True])
def test_K01_04_K01_05_K07_03_rename_retains_the_warning_until_corrected(tmp_path, zonal):
    path = tmp_path / "标题.smartapp"
    app, key = earlier(path, zonal=zonal)
    first = app.db.read(key)["current"]
    original = app.db.raster(key, 1, archive=True)
    app = Service(Project(path))
    state = run(app, key, "标题改成待核对")
    assert state["current"]["version"] == 2 and state["current"]["stats"] == first["stats"]
    assert "阈值" in state["entries"][-1]["answer"] and "原话" in state["entries"][-1]["answer"]
    assert any("阈值" in message for message in state["entries"][-1]["notices"])
    assert app.db.raster(key, 2, archive=True) == original
    corrected = run(app, key, "阈值改为5.000000000000001")["current"]
    assert corrected["version"] == 3 and corrected["stats"]["area"] == 0
    assert corrected["origins"]["threshold"]["turn"] == 3
    assert not any("原话" in msg for msg in corrected["notices"])
    assert run(app, key, "撤销")["current"] == state["current"]
    assert run(app, key, "重做")["current"] == corrected
    warnings = check(app, key).result["rasterReview"]
    assert [w["version"] for w in warnings] == [1, 2]
    assert app.db.read(key, 1)["current"] == first


@pytest.mark.parametrize("zonal", [False, True])
def test_K07_03_K01_04_complete_old_pending_without_reusing_a_rounded_value(tmp_path, zonal):
    path = tmp_path / "旧问题.smartapp"
    db = Project(path)
    key = db.create()
    files = pair()
    words = "比较两期影像，阈值" + LONG
    origins = {"threshold": {"source": "user", "turn": 1, "value": 5, "quote": "阈值" + LONG}}
    if zonal:
        files.append(parcels([(0, -20, 40, 0)]))
        words = "比较两期影像，第1波段，阈值" + LONG + "，按地块统计变化面积"
        origins["band"] = {"source": "user", "turn": 1, "value": 1, "quote": "第1波段"}
    pending = (
        {"zonalPending": {"band": 1, "threshold": 5}} if zonal else {"pairPending": {"threshold": 5}}
    )
    db.save(
        key,
        {"user": words, "answer": "待补充", "pendingOrigins": origins, **pending},
        expected=ChatPosition(0, 0, None),
        files=files,
        pending=True,
    )
    app = Service(Project(path))
    state = run(app, key, "地块源EPSG:4547" if zonal else "第1波段")
    assert not state["current"] and state["pending"]
    last = state["entries"][-1]
    assert "原话" in last["answer"] and "阈值" in last["answer"]
    assert last["pairPending"] == ({"band": 1, "source": 4547} if zonal else {"band": 1})
    assert "threshold" not in last["pendingOrigins"]
    first = run(Service(Project(path)), key, "阈值5.000000000000001")["current"]
    assert first["version"] == 1 and first["stats"]["area"] == 0
    assert ("zonal" in first) == zonal
    assert first["origins"]["band"]["turn"] == (1 if zonal else 2)
    assert first["origins"]["threshold"]["turn"] == 3
    assert "rasterReview" not in check(app, key).result
