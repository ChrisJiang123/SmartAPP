"""A read-only version graph includes detached branches, the active path and redo."""

import sqlite3

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_cli import invoke
from test_csv_points import table
from test_lineage import run
from test_project_audit import branch


@pytest.mark.parametrize("phrase", ["查看所有版本", "显示版本树", "看看版本分支", "查看版本关系"])
def test_K01_05_K03_04_show_sibling_and_redo_paths_without_moving_head(tmp_path, phrase):
    root, svc, k = branch(tmp_path)
    before = svc.state(k)
    state = run(svc, k, phrase)
    assert state["current"] == before["current"]
    nodes = state["entries"][-1]["branches"]
    assert [(r["version"], r["parent"], r["status"]) for r in nodes] == [
        (1, 0, "ancestor"),
        (2, 1, "detached"),
        (3, 1, "current"),
        (4, 3, "redo"),
    ]
    assert nodes[1]["command"] == "map.rename" and nodes[1]["title"] == "一期"
    assert all(set(r) == {"version", "parent", "status", "command", "title"} for r in nodes)
    code, response = invoke(
        "project.lineage", "--params", '{"branches":true}', "--project", str(root), "--chat", k
    )
    assert code == 0 and response["results"][0]["result"]["branches"] == nodes
    assert run(svc, k, "重做")["current"]["version"] == 4


def test_K01_05_branches_include_rootless_head_and_keep_question(tmp_path):
    svc = Service(Project(tmp_path / "版本.smartapp"))
    k = svc.db.create()
    zero = run(svc, k, "查看所有版本")["entries"][-1]
    assert zero["branches"] == [] and "还没有" in zero["answer"]
    f = table("id,x,y\nP01,3320113.397845,500000")
    question = run(svc, k, "转成经纬度", [f])
    reply = run(svc, k, "查看版本树")
    assert reply["pending"] == question["pending"] and "branches" in reply["entries"][-1]
    run(svc, k, "NE")
    assert run(svc, k, "EPSG:4547")["current"]["crs"] == 4490


def test_K01_05_no_partial_graph_or_conflicting_selection(tmp_path):
    _, svc, k = branch(tmp_path)
    p = ProjectRef(svc.db.path, k)
    assert (
        execute("project.lineage", {"branches": True, "version": 1}, [], workspace=p).error == "params"
    )
    with sqlite3.connect(svc.db.path) as db:
        db.execute("UPDATE versions SET parent=2 WHERE num=2")
    r = execute("project.lineage", {"branches": True}, [], workspace=p)
    assert r.error == "integrity" and not r.result
