"""The colour map describes classes, not raw values or a new land measurement."""

import numpy as np
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_raster_nodata import raster
from test_raster_preview_grid import pixels


def classes():
    first = np.full((3, 3, 2), 50, dtype=np.uint8)
    last = np.array(
        [
            [[60, 40], [60, 61], [51, 60]],
            [[50, 50], [40, 50], [50, 255]],
            [[255, 50], [255, 255], [40, 39]],
        ],
        dtype=np.uint8,
    )
    return [raster("255", values=first), raster("255", values=last, name="后期.tif")]


def test_K09_09_K11_04_K18_03_only_jointly_valid_class_transitions_are_comparable(tmp_path):
    app = Service(Project(tmp_path / "类别对照.smartapp"))
    chat = app.db.create()
    earlier = run(app, chat, "比较两期影像，第 1 波段，阈值 10", classes())["current"]
    state = run(app, chat, "比较两期影像，第 2 波段，阈值 10")
    old, new = state["before"], state["current"]
    assert old["version"] == earlier["version"] == new["parent"]
    assert old["dataset"] == new["dataset"] and old["extent"] == new["extent"]
    assert "previewGrid" not in old and "previewGrid" not in new
    a, b = pixels(old["preview"]), pixels(new["preview"])
    valid = (a[:, :, 3] == 255) & (b[:, :, 3] == 255)
    changed = np.any(a[:, :, :3] != b[:, :, :3], axis=2) & valid
    np.testing.assert_array_equal(changed, [[1, 0, 1], [0, 1, 0], [0, 0, 0]])
    assert old["stats"]["changed"] == 4 and new["stats"]["changed"] == 4
    assert old["stats"]["area"] == new["stats"]["area"] == 400
    renamed = run(app, chat, "标题改成类别变化")["current"]
    assert renamed["preview"] == new["preview"]
    assert run(app, chat, "撤回")["current"] == new
