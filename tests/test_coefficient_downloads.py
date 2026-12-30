"""The review must keep the bytes that explain each historical map."""

import hashlib
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import tifffile as tif
from sa_agent.work import Service
from sa_tools.project import Project
from test_coefficient_audit import prior
from test_lineage import run


def test_K01_05_K09_09_K18_03_recheck_preserves_both_archives_and_undo(tmp_path):
    path = tmp_path / "旧标定.smartapp"
    app, key = prior(path)
    old = app.state(key)["current"]
    original = app.db.raster(key, 1, archive=True)
    new = run(app, key, "比较两期影像，第 1 波段，阈值 1")["current"]
    new_data = app.db.raster(key, 2, archive=True)
    assert original != new_data
    assert run(app, key, "撤销")["current"] == old
    app = Service(Project(path))
    reviewed = run(app, key, "核对本次对话")
    assert reviewed["current"] == old
    assert reviewed["entries"][-1]["audit"]["rasterReview"] == [
        {"version": 1, "source": "pair", "reason": "offset", "band": 2}
    ]
    assert run(app, key, "重做")["current"] == new
    for result, archive, expected in [(old, original, 20), (new, new_data, 0)]:
        data = app.db.raster(key, result["version"], archive=True)
        assert data == archive and hashlib.sha256(data).hexdigest() == result["rasterId"]
        with ZipFile(BytesIO(data)) as bundle:
            delta = tif.imread(BytesIO(bundle.read("difference.tif")))
            np.testing.assert_equal(delta, np.full((2, 3), expected, dtype=np.float64))
