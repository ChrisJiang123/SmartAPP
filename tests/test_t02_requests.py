"""T02 vegetation preview. Only the requested result can appear on the map."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_ndvi import scene

REQUEST = "算一下这张影像的植被指数，出张图"


@pytest.mark.parametrize("phrase", [REQUEST, "求 NDVI，出图", "请计算单景植被指数，画张图"])
def test_K18_02_RS_F02_t02_map_request(tmp_path, phrase):
    app = Service(Project(tmp_path / "预览.smartapp"))
    key = app.db.create()
    result = run(app, key, phrase, [scene()])["current"]
    assert result["analysis"] == "ndvi" and result["rasterId"] and result["version"] == 1
    assert result["query"]["red_band"] == 2 and result["query"]["nir_band"] == 1


def test_K18_02_RS_F02_missing_labels_wait_for_answer(tmp_path):
    app = Service(Project(tmp_path / "补答.smartapp"))
    key = app.db.create()
    ask = run(app, key, REQUEST, [scene(labels=("", ""))])
    assert ask["pending"] and not ask["current"] and ask["entries"][-1]["bands"]
    result = run(app, key, "红光第2层，近红外第1层")["current"]
    assert result["analysis"] == "ndvi" and result["version"] == 1


@pytest.mark.parametrize(
    "text", ["不要" + REQUEST, REQUEST + "并导出PDF", REQUEST + "，再比较两期", "请算植被指数，不要出图"]
)
def test_K18_02_no_implicit_second_task(tmp_path, text):
    app = Service(Project(tmp_path / "范围.smartapp"))
    assert not run(app, app.db.create(), text, [scene()])["current"]
