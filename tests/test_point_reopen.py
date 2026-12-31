"""Lookup is read-only on a copied project and leaves outstanding questions alone."""

import json
import shutil

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_cli import invoke
from test_command_phrases import UTTERANCES
from test_lineage import run
from test_project_points import project_points


@pytest.mark.parametrize("command", ["survey.fit", "survey.helmert", "crs.custom", "crs.geographic"])
def test_K01_04_K03_06_K07_06_copied_chat_uses_the_original_map_coordinate(tmp_path, command):
    path = tmp_path / "原测点.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    make, words = UTTERANCES[command]
    first = run(app, key, words[0], make())["current"]
    point = first["rows"][-1]
    phrase = f"定位点号“{point['id']}”"
    located = run(app, key, phrase)
    assert located["current"] == first
    answer = located["entries"][-1]
    where = answer["pointLookup"]
    assert where["point"] == {k: point[k] for k in ("id", "east", "north")}
    if command == "crs.geographic":
        assert "经度" in answer["answer"] and "纬度" in answer["answer"]
    elif command == "crs.custom":
        assert "自定义投影" in answer["answer"] and "EPSG:None" not in answer["answer"]
    else:
        assert answer["answer"].count("米") == 2
    copy = shutil.copytree(path, tmp_path / "复查.smartapp")
    app = Service(Project(copy))
    assert app.db.read(key)["entries"][-1] == answer
    code, reply = invoke(
        "project.points",
        "--project",
        str(copy),
        "--chat",
        key,
        "--params",
        json.dumps({"point_id": point["id"]}),
    )
    assert code == 0 and reply["results"][0]["result"] == where
    assert run(app, key, "撤销")["current"] is None
    assert run(app, key, "重做")["current"] == first


def test_K07_06_K01_04_pending_band_and_files_survive_a_point_query(tmp_path):
    folder = tmp_path / "追问.smartapp"
    app, key, first = project_points(folder)
    question = run(app, key, "比较两期影像，第1波段", pair())
    assert question["pending"]
    located = run(app, key, "定位测点B20")
    assert located["entries"][-1]["pointLookup"]["point"]["id"] == "B20"
    assert located["pending"] == question["pending"] and located["current"] == first
    reopened = Service(Project(folder))
    state = run(reopened, key, "阈值5")
    assert state["current"]["analysis"] == "change"
    assert state["current"]["stats"]["changed"] == 2
    assert state["current"]["origins"]["band"]["turn"] == 2
    assert run(reopened, key, "撤销")["current"] == first
