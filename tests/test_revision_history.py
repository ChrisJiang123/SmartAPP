"""A sampled comparison is only a preview, the archive retains all input cells."""

import hashlib
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import tifffile as tif
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_raster_nodata import raster
from test_revision_classes import classes


def sampled():
    a = np.full((3, 1025), 50, dtype=np.uint8)
    b = a.copy()
    b[1, :] = 60
    return [raster(values=a), raster(values=b, name="后期.tif")]


def test_K09_09_K18_03_K11_04_sampled_preview_cannot_count_changed_cells(tmp_path):
    app = Service(Project(tmp_path / "完整差值.smartapp"))
    chat = app.db.create()
    older = run(app, chat, "比较两期影像，第 1 波段，阈值 11", sampled())["current"]
    newer = run(app, chat, "阈值改成 10")["current"]
    assert older["previewGrid"]["width"] == newer["previewGrid"]["width"] == 1024
    assert older["preview"] != newer["preview"] and newer["width"] == 1025
    assert newer["stats"]["changed"] == 1025 and newer["stats"]["area"] == 102500
    with ZipFile(BytesIO(app.db.raster(chat, 2, archive=True))) as bundle:
        cells = tif.imread(BytesIO(bundle.read("change.tif")))
        assert cells.shape == (3, 1025) and np.count_nonzero(cells == 1) == 1025


def test_K09_09_K18_03_K11_04_reopen_after_a_rename_and_redownload_both_class_maps(tmp_path):
    path = tmp_path / "两版位置.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    first = run(app, key, "比较两期影像，第 1 波段，阈值 10", classes())["current"]
    second = run(app, key, "比较两期影像，第 2 波段，阈值 10")["current"]
    renamed = run(app, key, "标题改成两版对照")["current"]
    assert renamed["preview"] == second["preview"] and first["preview"] != second["preview"]
    assert run(app, key, "撤销")["current"] == second
    app = Service(Project(path))
    assert run(app, key, "重做")["current"] == renamed
    for version, expected in (
        (first, [[1, 1, 0], [0, 2, 0], [255, 255, 2]]),
        (second, [[2, 1, 1], [0, 0, 255], [0, 255, 2]]),
    ):
        data = app.db.raster(key, version["version"], archive=True)
        assert hashlib.sha256(data).hexdigest() == version["rasterId"]
        with ZipFile(BytesIO(data)) as bundle:
            np.testing.assert_equal(tif.imread(BytesIO(bundle.read("change.tif"))), expected)
