"""The versions held for comparison are independent of what the viewer happens to show."""

import hashlib

from sa_agent.work import Service
from sa_tools.project import Project
from test_integer_audit import prior
from test_lineage import run
from test_ndvi import scene


def test_K09_09_K11_04_K18_03_previous_title_is_separate_from_band_roles(tmp_path):
    path = tmp_path / "植被版本.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    run(app, key, "求 NDVI，红光第２波段", [scene(labels=("", ""))])
    first = run(app, key, "近红外第1层")["current"]
    run(app, key, "查看来源")
    renamed = run(app, key, "标题改成试验地植被")
    assert renamed["before"] == first
    second = renamed["current"]
    assert second["query"] == first["query"] | {"title": "试验地植被"}
    assert first["query"] == {"title": "NDVI", "red_band": 2, "nir_band": 1}
    assert second["rasterId"] == first["rasterId"]
    app = Service(Project(path))
    assert run(app, key, "撤销")["current"] == first
    assert run(app, key, "重做")["current"] == second


def test_K09_09_K18_03_K11_04_compare_after_resuming_keeps_all_downloads(tmp_path):
    path = tmp_path / "图层预览.smartapp"
    app, key = prior(path)
    old = app.state(key)["current"]
    selected = run(app, key, "比较两期影像，第 2 波段，阈值 5")["current"]
    run(app, key, "核对本次对话")
    latest = run(app, key, "阈值改成 9")["current"]
    assert latest["query"]["band"] == 2 and latest["stats"]["changed"] == 0
    assert selected["stats"]["changed"] == 1
    reopened = Service(Project(path))
    assert run(reopened, key, "撤销")["current"] == selected
    assert run(reopened, key, "重做")["current"] == latest
    for record in (old, selected, latest):
        data = reopened.db.raster(key, record["version"], archive=True)
        assert hashlib.sha256(data).hexdigest() == record["rasterId"]
