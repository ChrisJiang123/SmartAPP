"""Identical computed limits do not make their source quotes interchangeable."""

import hashlib

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_project_audit import check
from test_recorded_threshold import earlier


@pytest.mark.parametrize("zonal", [False, True])
def test_K11_04_K01_05_K18_03_same_value_with_corrected_quote(tmp_path, zonal):
    path = tmp_path / "重新确认.smartapp"
    app, key = earlier(path, zonal=zonal)
    old = app.db.read(key)["current"]
    sha = hashlib.sha256(app.db.raster(key, 1, archive=True)).hexdigest()
    assert old["rasterId"] == sha
    second = run(app, key, "阈值改为5")["current"]
    assert second["stats"] == old["stats"] and second["query"] == old["query"]
    assert second["origins"]["threshold"]["quote"] == "阈值改为5"
    assert second["origins"]["threshold"]["turn"] == 2
    reopened = Service(Project(path))
    named = run(reopened, key, "标题改为已核对")
    assert "原话" not in named["entries"][-1]["answer"]
    assert named["current"]["version"] == 3
    assert run(reopened, key, "撤销")["current"] == second
    seen = run(reopened, key, "核对本次对话")
    (message,) = seen["entries"][-1]["problems"]
    assert "第 1 版" in message and "原话" in message
    assert run(reopened, key, "重做")["current"] == named["current"]
    assert [item["version"] for item in check(reopened, key).result["rasterReview"]] == [1]
    assert reopened.db.read(key, 1)["current"] == old
    assert hashlib.sha256(reopened.db.raster(key, 1, archive=True)).hexdigest() == sha
