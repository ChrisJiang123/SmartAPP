"""An audit must not replace the old download with the corrected map."""

import hashlib
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import tifffile as tif
from sa_agent.work import Service
from sa_tools.project import Project
from test_difference_audit import previous
from test_lineage import run
from test_prior_differences import warning


def test_K01_05_K11_04_K18_03_history_uses_original_and_current_downloads(tmp_path):
    path = tmp_path / "相减与换层.smartapp"
    app, key = previous(path)
    old = app.state(key)["current"]
    original = app.db.raster(key, 1, archive=True)
    new = run(app, key, "比较两期影像，第 2 波段，阈值 1")["current"]
    assert old["stats"]["increase"] == new["stats"]["decrease"] == 1
    assert run(app, key, "撤回")["current"] == old
    app = Service(Project(path))
    reviewed = run(app, key, "核对本次对话")
    assert reviewed["entries"][-1]["audit"]["rasterReview"] == [{"version": 1, **warning()}]
    assert run(app, key, "重做")["current"] == new
    assert app.db.raster(key, 1, archive=True) == original
    for result, expected in ((old, 1), (new, -2)):
        raw = app.db.raster(key, result["version"], archive=True)
        assert hashlib.sha256(raw).hexdigest() == result["rasterId"]
        with ZipFile(BytesIO(raw)) as bundle:
            np.testing.assert_equal(
                tif.imread(BytesIO(bundle.read("difference.tif"))), [[expected, 0], [0, 0]]
            )
