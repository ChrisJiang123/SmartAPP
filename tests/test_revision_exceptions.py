"""A changed preview byte alone is not sufficient for highlighting."""

import numpy as np
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_raster_nodata import raster
from test_raster_preview_grid import pixels


def validity_only():
    a = np.full((2, 2, 2), 50, dtype=np.uint8)
    b = np.array([[[255, 60], [50, 255]], [[60, 60], [40, 40]]], dtype=np.uint8)
    return [raster("255", values=a), raster("255", values=b, name="另一时段.tif")]


def test_K09_09_K11_04_no_comparable_class_changes_on_validity_only_replacement(tmp_path):
    app = Service(Project(tmp_path / "有效范围.smartapp"))
    key = app.db.create()
    first = run(app, key, "比较两期影像，第 1 波段，阈值 10", validity_only())["current"]
    state = run(app, key, "比较两期影像，第 2 波段，阈值 10")
    second = state["current"]
    assert first["stats"]["changed"] == 2 and second["stats"]["changed"] == 3
    assert first["dataset"] == second["dataset"] and first["version"] == second["parent"]
    before, after = pixels(first["preview"]), pixels(second["preview"])
    np.testing.assert_equal(np.any(before != after, axis=2), [[1, 1], [0, 0]])
    np.testing.assert_equal(np.minimum(before[:, :, 3], after[:, :, 3]), [[0, 0], [255, 255]])
    assert run(app, key, "撤销")["current"] == first
    assert run(app, key, "重做")["current"] == second
