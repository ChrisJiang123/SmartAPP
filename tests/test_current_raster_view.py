"""The only updated cell sits on the left, where a half-covered map hides it."""

import numpy as np
from test_integer_audit import prior
from test_lineage import run
from test_raster_preview_grid import pixels


def test_K09_09_K11_04_K18_03_only_upper_left_pixel_changes_on_the_same_grid(tmp_path):
    service, key = prior(tmp_path / "更新位置.smartapp")
    state = run(service, key, "比较两期影像，第 2 波段，阈值 5")
    before, after = state["before"], state["current"]
    assert (before["version"], after["version"]) == (1, 2)
    assert before["dataset"] == after["dataset"]
    assert before["extent"] == after["extent"]
    old, new = pixels(before["preview"]), pixels(after["preview"])
    np.testing.assert_equal(np.any(old != new, axis=-1), [[True, False], [False, False]])
    assert after["stats"]["increase"] == 1 and before["stats"]["increase"] == 0
    assert run(service, key, "撤销")["current"]["preview"] == before["preview"]
    assert run(service, key, "重做")["current"]["preview"] == after["preview"]
