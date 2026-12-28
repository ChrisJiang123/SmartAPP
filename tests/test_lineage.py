import hashlib
import json
import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_csv_points import table
from test_projection import points
from test_service import ready


def run(app, key, text, inputs=None):
    app.submit(key, text, inputs or [])
    return ready(app, key)


@pytest.mark.parametrize(
    "request_text", ["这张图是怎么来的？", "查看成果来源", "追溯这版", "这张图用了哪些数据"]
)
def test_K01_05_lineage_chat_branch_and_redo(tmp_path, request_text):
    svc = Service(Project(tmp_path / "新项目.smartapp"))
    k = svc.db.create()
    a = run(svc, k, "EPSG:4547", points())["current"]
    b = run(svc, k, "加带号")["current"]
    assert run(svc, k, "撤回")["current"] == a
    state = run(svc, k, request_text)
    assert state["current"] == a and state["pending"] is None
    flow = state["entries"][-1]["lineage"]
    assert len(flow) == 1 and flow[0]["version"] == 1 and flow[0]["crs"] == 4547
    assert flow[0]["sources"][0]["sha256"] == hashlib.sha256(points()[0].content.encode()).hexdigest()
    assert "content" not in str(flow)
    assert run(svc, k, "重做")["current"] == b
    run(svc, k, "撤销")
    c = run(svc, k, "把标题改成测区")["current"]
    run(svc, k, "第2版是怎么来的")
    old = ready(svc, k)["entries"][-1]["lineage"]
    assert [r["version"] for r in old] == [1, 2] and old[-1]["params"]["prefix"]
    branch = run(svc, k, "查看来源")
    assert branch["current"] == c
    assert [r["version"] for r in branch["entries"][-1]["lineage"]] == [1, 3]
    assert branch["entries"][-1]["lineage"][-1]["command"] == "map.rename"


def test_K01_05_pending_is_unchanged(tmp_path):
    svc = Service(Project(tmp_path / "点表.smartapp"))
    key = svc.db.create()
    run(svc, key, "EPSG:4547", points())
    f = table("id,x,y\nP01,3320113.397845,500000")
    initial = run(svc, key, "转成经纬度", [f])
    info = run(svc, key, "查看第1版来源")
    assert info["entries"][-1]["lineage"][0]["crs"] == 4547
    assert info["pending"] == initial["pending"]
    run(svc, key, "NE")
    assert run(svc, key, "EPSG:4547")["current"]["crs"] == 4490


def test_K01_05_missing_and_changed_input(tmp_path):
    app = Service(Project(tmp_path / "地图.smartapp"))
    k = app.db.create()
    first = run(app, k, "用示例数据试试")["current"]
    other = app.db.create()
    for key in (k, other):
        msg = run(app, key, "查看第2版来源")["entries"][-1]
        assert "找不到" in msg["answer"] and "lineage" not in msg
    with sqlite3.connect(app.db.path) as db:
        db.execute("UPDATE inputs SET files='[]'")
    broken = run(app, k, "查看来源")
    assert broken["current"] == first and "lineage" not in broken["entries"][-1]
    assert "不一致" in broken["entries"][-1]["answer"]
    with pytest.raises(Issue, match="integrity"):
        app.db.lineage(k, 1)


def test_K03_06_lineage_readonly_cli(tmp_path):
    root = tmp_path / "历史 项目.smartapp"
    svc = Service(Project(root))
    k = svc.db.create()
    run(svc, k, "用示例数据试试")
    run(svc, k, "改成800米")
    original = svc.state(k)
    assert not describe("project.lineage")["modifies"]
    assert execute("project.lineage", {}, []).error == "project_scope"
    options = ["project.lineage", "--chat", k, "--project", str(root), "--params"]
    code, out = invoke(*options, json.dumps({"version": 1}))
    assert code == 0 and out["results"][0]["outcome"] == "unchanged"
    assert len(out["results"][0]["result"]["lineage"]) == 1
    code, out = invoke(*options, "{}")
    assert code == 0 and out["results"][0]["result"]["lineage"][-1]["params"]["radius"] == 800
    assert svc.state(k) == original
    fake = tmp_path / "无记录.smartapp"
    args = ["project.lineage", "--chat", k, "--project", str(fake), "--params", "{}"]
    assert invoke(*args, "--dry-run")[0] == 0 and not fake.exists()
    assert invoke(*args)[0] and not fake.exists()
