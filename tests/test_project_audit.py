"""A copied chat must retain all branches, attached sources and stored exports."""

import json
import shutil
import sqlite3
import threading

import pytest
from sa_agent.work import Service
from sa_tools import audit as audit_module
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import describe, execute
from test_change import pair
from test_cli import invoke
from test_csv_points import table
from test_lineage import run
from test_ndvi import scene
from test_projection import points
from test_service import ready
from test_uncovered import dataset


def branch(tmp_path):
    root = tmp_path / "复制前.smartapp"
    service = Service(Project(root))
    key = service.db.create()
    run(service, key, "计算 NDVI", [scene()])
    run(service, key, "标题改成一期")
    run(service, key, "撤销")
    run(service, key, "转成2000三度带114度", points())
    run(service, key, "比较两期影像，第 1 波段，阈值 5", pair())
    run(service, key, "撤回")
    return root, service, key


def check(svc, key):
    return execute("project.audit", {}, [], workspace=ProjectRef(svc.db.path, key))


def test_K01_01_K01_04_K01_05_copy_project_and_verify_each_branch(tmp_path):
    root, svc, key = branch(tmp_path)
    original = svc.state(key)
    assert original["current"]["version"] == 3
    dest = shutil.copytree(root, tmp_path / "异机副本.smartapp")
    copy = Service(Project(dest))
    assert copy.state(key) == original
    report = check(copy, key)
    assert not report.error and report.outcome == "unchanged"
    assert report.result == {
        "versions": 4,
        "batches": 3,
        "files": 4,
        "rasters": 2,
        "vectors": 0,
        "legacy": 0,
        "pending": False,
    }
    assert copy.state(key) == original
    assert not describe("project.audit")["modifies"]
    status, reply = invoke("project.audit", "--project", str(dest), "--chat", key, "--params", "{}")
    assert status == 0 and reply["results"][0]["result"] == report.result
    assert "测点" not in str(reply)
    assert run(copy, key, "重做")["current"]["version"] == 4
    assert svc.state(key) == original


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE versions SET parent=2 WHERE num=2",
        "DELETE FROM versions WHERE num=2",
        "UPDATE redo SET num=1",
        "UPDATE rasters SET content=x'01'",
        "UPDATE inputs SET files='[]'",
        "DELETE FROM source_hashes",
        "INSERT INTO actions(chat,num,command) SELECT id,9,'map.rename' FROM chats",
        "UPDATE chats SET head=99",
        "UPDATE chats SET entries=json_set(entries,'$[0].version',99)",
        "UPDATE versions SET result=json_remove(result,'$.analysis') WHERE num=1",
        "UPDATE versions SET result=json_set(result,'$.query.title','changed') WHERE num=2",
        "UPDATE versions SET result=json_remove(result,'$.rasterId') WHERE num=1",
    ],
)
def test_K01_05_invalid_branch_redo_or_export_is_detected(tmp_path, statement):
    _, svc, key = branch(tmp_path)
    with sqlite3.connect(svc.db.path) as db:
        db.execute(statement)
    reply = check(svc, key)
    assert reply.error == "integrity" and not reply.result


@pytest.mark.parametrize("words", ["核对本次对话", "检查这次对话的数据", "验证对话完整性"])
def test_K01_05_audit_preserves_pending_question_and_does_not_read_other_chats(tmp_path, words):
    _, svc, key = branch(tmp_path)
    other = svc.db.create()
    run(svc, other, "用示例数据试试")
    with sqlite3.connect(svc.db.path) as db:
        db.execute("UPDATE versions SET result=? WHERE chat=?", (json.dumps({}), other))
    assert check(svc, other).error == "integrity" and not check(svc, key).error
    f = table("id,x,y\nP01,3320113.397845,500000")
    prompt = run(svc, key, "转成经纬度", [f])
    audit = run(svc, key, words)
    assert audit["current"] == prompt["current"] and audit["pending"] == prompt["pending"]
    assert "4 个版本" in audit["entries"][-1]["answer"]
    assert audit["entries"][-1]["choiceKind"] == prompt["entries"][-1]["choiceKind"]
    run(svc, key, "NE")
    assert run(svc, key, "EPSG:4547")["current"]["crs"] == 4490


def test_K01_05_missing_early_origins_are_reported(tmp_path):
    _, svc, key = branch(tmp_path)
    with sqlite3.connect(svc.db.path) as db:
        db.execute("DELETE FROM actions WHERE num=2")
        db.execute("UPDATE versions SET result=json_remove(result,'$.origins') WHERE num=1")
    assert check(svc, key).result["legacy"] == 2
    answer = run(svc, key, "检查本次对话")["entries"][-1]
    assert "2 个早期版本" in answer["answer"]


def test_K03_06_no_writes_on_missing_scope(tmp_path):
    fake = tmp_path / "不存在.smartapp"
    args = ["project.audit", "--project", str(fake), "--chat", "missing", "--params", "{}"]
    assert execute("project.audit", {}, []).error == "project_scope"
    assert invoke(*args, "--dry-run")[0] == 0 and not fake.exists()
    assert invoke(*args)[0] != 0 and not fake.exists()


def test_K01_05_vector_download_hash_including_renames(tmp_path):
    svc = Service(Project(tmp_path / "未覆盖.smartapp"))
    key = svc.db.create()
    assert check(svc, key).result["versions"] == 0
    run(svc, key, "半径10米缓冲区", dataset())
    run(svc, key, "导出未覆盖面")
    run(svc, key, "标题改成未覆盖区域")
    report = check(svc, key)
    assert report.result["vectors"] == 1 and report.result["versions"] == 3
    with sqlite3.connect(svc.db.path) as db:
        db.execute("UPDATE vector_exports SET content=x'01'")
    assert check(svc, key).error == "integrity"


def test_K01_05_K17_07_cancel_keeps_current_and_uses_actual_step_count(tmp_path, monkeypatch):
    _, svc, key = branch(tmp_path)
    current = svc.state(key)["current"]
    blocked, go = threading.Event(), threading.Event()
    original = audit_module._blob

    def hold(*args):
        blocked.set()
        assert go.wait(5)
        return original(*args)

    monkeypatch.setattr(audit_module, "_blob", hold)
    svc.submit(key, "核对本次对话", [])
    try:
        assert blocked.wait(3)
        busy = svc.state(key)["busy"]
        assert busy["total"] == 3 and len(busy["steps"]) == 2
        svc.stop(key)
    finally:
        go.set()
    assert ready(svc, key)["current"] == current
