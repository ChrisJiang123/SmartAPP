"""The repair request identifies the input, and cannot replace a saved result."""

import base64
import hashlib
import io
from zipfile import ZipFile

import numpy as np
import pytest
import tifffile as tif
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_raster_nodata import raster

PROMPT = "比较两期影像，第 1 波段，阈值 5"


def replacements():
    after = {"name": "后期.tif", "values": ((10, 10), (32, 11))}
    return (
        raster("256", **after),
        raster(extra=[(33550, "d", 3, (100.0, 100.0, 0.0), False)], **after),
        raster(**after),
    )


def test_K01_04_K18_03_RS_D04_failed_replacement_then_reopen_undo_and_export(tmp_path):
    path = tmp_path / "标签复查.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    bad, duplicate, fixed = replacements()
    scene = raster()
    previous = run(app, k, PROMPT, [scene, raster("10", name="后期.tif")])["current"]
    assert previous["stats"]["changed"] == 0 and previous["stats"]["valid"] == 3
    old = app.db.raster(k, 1, archive=True)
    for wrong, reason in ((bad, "无数据值"), (duplicate, "像元大小")):
        state = run(app, k, PROMPT, [scene, wrong])
        last = state["entries"][-1]
        assert state["current"] == previous and not last.get("version")
        assert "多波段" not in last["answer"] and "单景" not in last["answer"]
        if wrong == bad:
            assert "后期.tif" in last["answer"] and reason in last["answer"]
        else:
            assert (
                "两期" in last["answer"]
                and "后期" in last["problems"][0]
                and reason in last["problems"][0]
            )
        assert app.db.raster(k, 1, archive=True) == old
    app = Service(Project(path))
    fresh = run(app, k, PROMPT, [scene, fixed])["current"]
    assert fresh["version"] == 2 and fresh["stats"]["valid"] == 4
    assert fresh["stats"]["area"] == 100 and fresh["stats"]["increase"] == 1
    new = app.db.raster(k, 2, archive=True)
    with ZipFile(io.BytesIO(new)) as archive:
        np.testing.assert_equal(tif.imread(io.BytesIO(archive.read("change.tif"))), [[1, 0], [0, 0]])
    app = Service(Project(path))
    assert run(app, k, "撤销")["current"] == previous
    assert run(app, k, "重做")["current"] == fresh
    assert app.db.raster(k, 2, archive=True) == new and app.db.raster(k, 1, archive=True) == old


@pytest.mark.parametrize("phrase", ["算一下植被指数", "检查影像波段", "这份数据有什么问题"])
def test_RS_D04_K18_03_declared_nodata_failure_names_the_actual_file(tmp_path, phrase):
    app = Service(Project(tmp_path / "标签.smartapp"))
    file = raster("256", name="测区.tif", values=(((0, 10), (32, 11)), ((7, 2), (8, 14))))
    digest = hashlib.sha256(base64.b64decode(file.content)).hexdigest()
    result = run(app, app.db.create(), phrase, [file])
    last = result["entries"][-1]
    assert not result["current"] and "无数据值" in last["answer"] and "测区.tif" in last["answer"]
    assert "多波段" not in last["answer"] and "problems" not in last
    assert hashlib.sha256(base64.b64decode(file.content)).hexdigest() == digest


def test_K18_03_desktop_rechecks_preserve_the_base_and_both_rejection_cases(monkeypatch):
    import desktop_inputs

    cases = desktop_inputs.raster_rechecks()
    expected = [raster(), *replacements()]
    assert cases["replacements"] == [item.model_dump() for item in expected]
    monkeypatch.setattr(desktop_inputs, "inputs", lambda: {"files": ["base"]})
    assert desktop_inputs.desktop_dataset() == {"files": ["base"], **cases}
    monkeypatch.setattr(desktop_inputs, "inputs", lambda: {"replacements": []})
    with pytest.raises(ValueError, match="重名"):
        desktop_inputs.desktop_dataset()
