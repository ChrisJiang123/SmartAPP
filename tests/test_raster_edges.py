"""Keep both corner cells in the data and in the exact preview while the map refits."""

import io
from zipfile import ZipFile

import numpy as np
import tifffile as tif
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_raster_nodata import raster
from test_raster_preview_grid import pixels


def corner_pair():
    initial = np.full((33, 33), 50, dtype=np.uint8)
    final = initial.copy()
    final[0, [0, -1]] = 60
    final[-1, [0, -1]] = 40
    files = [raster(values=initial), raster(values=final, name="后期.tif")]
    return initial, final, files


def test_K09_09_K11_04_K18_03_only_first_and_last_rows_contain_a_change(tmp_path):
    app = Service(Project(tmp_path / "图幅四角.smartapp"))
    chat = app.db.create()
    initial, final, files = corner_pair()
    old = run(app, chat, "比较两期影像，第 1 波段，阈值 11", files)["current"]
    current = run(app, chat, "阈值改成 10")["current"]
    assert old["stats"]["changed"] == 0 and current["stats"]["changed"] == 4
    assert current["extent"] == old["extent"]
    assert "previewGrid" not in current
    changed = np.any(pixels(old["preview"]) != pixels(current["preview"]), axis=-1)
    np.testing.assert_array_equal(changed, initial != final)
    with ZipFile(io.BytesIO(app.db.raster(chat, current["version"], archive=True))) as z:
        data = tif.imread(io.BytesIO(z.read("difference.tif")))
        np.testing.assert_array_equal(data, final.astype(int) - initial)
