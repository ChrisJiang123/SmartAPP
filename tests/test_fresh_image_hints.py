"""The suggested first question must apply when previous decisions are still pending."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_ndvi import scene
from test_raster_nodata import raster


@pytest.mark.parametrize("image", [scene(), raster()])
def test_K11_04_K18_03_K07_03_fresh_inspection_replaces_a_pending_pair_request(tmp_path, image):
    app = Service(Project(tmp_path / "新附件.smartapp"))
    key = app.db.create()
    waiting = run(app, key, "核对两期影像，第1波段", pair())
    assert waiting["pending"] and waiting["entries"][-1]["checkedBand"]
    inspected = run(app, key, "这份数据有什么问题", [image])
    last = inspected["entries"][-1]
    assert not inspected["current"] and "阈值" not in last["answer"]
    assert not last.get("checkedBand") and not last.get("pairPending")
    assert last["bands"]["name"] == image.name
    assert not run(app, key, "阈值5")["current"]
