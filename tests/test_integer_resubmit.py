"""A different test pair is a control, never an automatic edit of an inexact input."""

import io
from zipfile import ZipFile

import numpy as np
import tifffile as tif
from sa_agent.work import Service
from sa_tools.project import Project
from test_integer_raster import images
from test_lineage import run
from test_raster_replacement import PROMPT


def test_K11_04_K18_03_RS_D04_no_result_on_precision_loss_then_reopen_the_control(tmp_path):
    path = tmp_path / "像元复查.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    a, b = images(2**56, 6, "uint64")
    original = a.content, b.content
    blocked = run(app, key, PROMPT, [a, b])
    entry = blocked["entries"][-1]
    assert not blocked["current"] and not entry.get("version")
    assert "后期影像" in entry["answer"] and "第 1 层" in entry["answer"]
    assert "精度" in entry["answer"] and "整数" in entry["answer"]
    assert ".tif" not in entry["answer"]
    app = Service(Project(path))
    good = run(app, key, PROMPT, list(images(2**53, 6, "uint64")))["current"]
    assert good["version"] == 1
    assert good["stats"]["increase"] == 1 and good["stats"]["area"] == 100
    first = app.db.raster(key, 1, archive=True)
    with ZipFile(io.BytesIO(first)) as bundle:
        grid = tif.imread(io.BytesIO(bundle.read("difference.tif")))
        np.testing.assert_array_equal(grid, [[6, 0], [0, 0]])
    failed = run(app, key, PROMPT, [b, a])
    assert failed["current"] == good and "前期影像" in failed["entries"][-1]["answer"]
    assert not failed["entries"][-1].get("version")
    app = Service(Project(path))
    assert app.db.raster(key, 1, archive=True) == first
    assert original == (a.content, b.content)


def test_K18_03_keep_the_integer_trials_in_the_desktop_recheck_set():
    from desktop_inputs import raster_rechecks

    checks = raster_rechecks()
    assert "replacements" in checks
    inputs = [*images(2**56, 6, "uint64"), *images(2**53, 6, "uint64")]
    assert checks["integerPairs"] == [item.model_dump() for item in inputs]
