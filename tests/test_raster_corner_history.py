"""Views of a saved result are independent of later parameter changes."""

from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_raster_edges import corner_pair
from test_raster_title_edges import CAPTION


def test_K09_09_K11_04_K18_03_restore_corners_after_recomputing_from_renamed_map(tmp_path):
    path = tmp_path / "局部核对.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    files = corner_pair()[2]
    initial = run(app, key, "比较两期影像，第 1 波段，阈值 11", files)["current"]
    revised = run(app, key, "阈值改成 10")["current"]
    named = run(app, key, "标题改成" + CAPTION)["current"]
    assert named["stats"] == revised["stats"] and revised["stats"]["area"] == 400
    saved = app.db.raster(key, 3, archive=True)
    new = run(app, key, "阈值改成 11")["current"]
    assert new["query"]["title"] == CAPTION and new["stats"]["changed"] == 0
    assert new["version"] == 4 and new["preview"] == initial["preview"]
    app = Service(Project(path))
    assert run(app, key, "撤回")["current"] == named
    assert app.db.raster(key, 3, archive=True) == saved
    assert run(app, key, "重做")["current"] == new
