"""Review the selected historical threshold while keeping both class maps unchanged."""

import hashlib
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import tifffile as tif
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_threshold_audit import previous
from test_threshold_history import finding


def test_K01_05_K11_04_K18_03_versioned_threshold_and_reopened_downloads(tmp_path):
    path = tmp_path / "原件比例.smartapp"
    app, key = previous(path)
    first = app.state(key)["current"]
    old_data = app.db.raster(key, 1, archive=True)
    second = run(app, key, "阈值改成 2")["current"]
    new_data = app.db.raster(key, 2, archive=True)
    assert old_data != new_data
    assert run(app, key, "撤销")["current"] == first
    app = Service(Project(path))
    review = run(app, key, "核对本次对话")
    assert review["current"] == first
    assert review["entries"][-1]["audit"]["rasterReview"] == [{"version": 1, **finding()}]
    assert run(app, key, "重做")["current"] == second
    for result, archive, changed in [(first, old_data, 1), (second, new_data, 0)]:
        data = app.db.raster(key, result["version"], archive=True)
        assert data == archive and hashlib.sha256(data).hexdigest() == result["rasterId"]
        with ZipFile(BytesIO(data)) as bundle:
            classes = tif.imread(BytesIO(bundle.read("change.tif")))
            np.testing.assert_equal(classes, [[0, 0], [0, changed]])
