"""Re-use the same attachments after an incompatible map projection."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_cli import invoke
from test_gis import Q
from test_lineage import run
from test_pacific_seams import crossing

REQUEST = "源 EPSG:3832，计算投影 EPSG:3395，学校周边做500米缓冲区"


@pytest.mark.parametrize("words", ["改用计算投影 EPSG:3832", REQUEST.replace("3395", "3832")])
def test_K03_04_K07_06_K18_03_keep_original_attachments_across_a_restart(tmp_path, words):
    path = tmp_path / "改用连续投影.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    before = run(app, key, "用示例数据试试")["current"]
    issue = run(app, key, REQUEST, crossing())
    assert issue["current"] == before
    assert issue["pending"] and "180° 经线" in issue["entries"][-1]["answer"]
    app = Service(Project(path))
    fixed = run(app, key, words)
    result = fixed["current"]
    assert result["version"] == 2 and result["sourceCrs"] == result["crs"] == 3832
    assert result["query"]["radius"] == 500 and result["query"]["site_label"] == "学校"
    assert result["area"] == result["covered"] == 10000 and result["rows"][0]["distance"] == 0
    assert "投影变形" in fixed["entries"][-1]["answer"]
    assert run(app, key, "撤销")["current"] == before
    assert run(Service(Project(path)), key, "重做")["current"] == result


def test_K03_04_K18_03_cli_same_grid_and_file_diagnostics(tmp_path):
    names = []
    for item in crossing():
        path = tmp_path / item.name
        path.write_text(item.content, encoding="utf-8")
        names.append(str(path))

    def run_with(code):
        return invoke(
            "gis.buffer", "--input", *names, "--params", json.dumps(Q | {"source": 3832, "epsg": code})
        )

    status, rejected = run_with(3395)
    (issue,) = rejected["results"]
    assert status and issue["error"] == "crs" and not issue["result"]
    assert "180° 经线" in issue["notices"][0] and "地块.geojson" in issue["notices"][0]
    status, fixed = run_with(3832)
    assert not status and fixed["results"][0]["result"]["covered"] == 10000
    assert all((tmp_path / item.name).read_text("utf-8") == item.content for item in crossing())
