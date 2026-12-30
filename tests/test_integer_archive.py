"""Changing a band and reviewing an old issue may not rewrite downloaded data."""

import hashlib
import io
from zipfile import ZipFile

import numpy as np
import tifffile as tif
from sa_agent.work import Service
from sa_tools.project import Project
from test_integer_audit import prior
from test_lineage import run


def test_K11_04_K01_05_K18_03_read_two_original_downloads_after_a_detached_review(tmp_path):
    path = tmp_path / "变化对照.smartapp"
    app, key = prior(path, prompt="大整数影像对照，第 1 波段，阈值 5")
    old = app.state(key)["current"]
    control = run(app, key, "比较两期影像，第 2 波段，阈值 5")["current"]
    assert control["version"] == 2 and control["stats"]["area"] == 100
    assert run(app, key, "撤销")["current"] == old
    app = Service(Project(path))
    review = run(app, key, "核对本次对话")
    assert review["current"] == old
    assert review["entries"][-1]["audit"]["rasterReview"] == [
        {"version": 1, "source": "after", "reason": "integer", "band": 1}
    ]
    assert run(app, key, "重做")["current"] == control
    for record, first in ((old, 0), (control, 6)):
        data = app.db.raster(key, record["version"], archive=True)
        assert hashlib.sha256(data).hexdigest() == record["rasterId"]
        with ZipFile(io.BytesIO(data)) as archive:
            np.testing.assert_equal(
                tif.imread(io.BytesIO(archive.read("difference.tif"))), [[first, 0], [0, 0]]
            )
