"""Correcting an invalid band selection should resume the requested NDVI calculation."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_ndvi import scene

BAD = "计算植被指数，红光第1层，近红外第2层"
FIX = "红光第2层，近红外第1层"


@pytest.mark.parametrize("text", [BAD, "计算NDVI，红光1", "计算NDVI，红光9，近红外1"])
def test_RS_F02_K07_03_resume_after_invalid_manual_choice(tmp_path, text):
    path = tmp_path / "读图.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    waiting = run(app, key, text, [scene()])
    assert waiting["pending"] and not waiting["current"]
    app = Service(Project(path))
    corrected = run(app, key, FIX)
    out = corrected["current"]
    assert out and out["analysis"] == "ndvi" and out["version"] == 1
    assert out["stats"]["mean"] == pytest.approx(0.125)
    for field in ("red_band", "nir_band"):
        assert out["origins"][field]["turn"] == 2


def test_RS_F02_K07_03_inspection_is_not_implicit_calculation(tmp_path):
    app = Service(Project(tmp_path / "检查.smartapp"))
    k = app.db.create()
    waiting = run(app, k, "红光第1层，近红外第2层", [scene()])
    assert not waiting["current"] and waiting["pending"]
    check = run(app, k, FIX)
    assert not check["current"] and check["entries"][-1]["bands"]["origin"] == "user"


def test_RS_F02_K07_03_never_reuse_rejected_band_on_replacement(tmp_path):
    app = Service(Project(tmp_path / "换图.smartapp"))
    key = app.db.create()
    waiting = run(app, key, BAD, [scene()])
    assert not waiting["current"]
    question = run(app, key, "计算植被指数", [scene(labels=("", ""))])
    assert question["pending"] and not question["current"]
    assert not question["entries"][-1]["pendingBands"]
    assert not question["entries"][-1]["pendingOrigins"]


def test_RS_F02_K07_03_report_detected_roles_before_retry(tmp_path):
    app = Service(Project(tmp_path / "原件.smartapp"))
    k = app.db.create()
    waiting = run(app, k, BAD, [scene()])
    problem = waiting["entries"][-1]["problems"][0]
    assert "红光第 2 层" in problem and "近红外第 1 层" in problem
    assert waiting["entries"][-1]["pendingOrigins"] == {}
