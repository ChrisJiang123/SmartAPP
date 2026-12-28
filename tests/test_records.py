import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_spec.models import Issue
from sa_tools.project import Project, ProjectRef
from sa_tools.records import TABLES
from sa_tools.registry import execute
from test_change import pair
from test_lineage import run
from test_ndvi import scene

MARKER = "record-for-cleanup-39cd1b"


def test_K01_09_clear_local_only_with_review(tmp_path):
    root = tmp_path / "本机.smartapp"
    app = Service(Project(root))
    key = app.db.create()
    result = run(app, key, "比较两期影像，第1波段，阈值5", pair())["current"]
    run(app, key, "把标题改成" + MARKER)
    run(app, key, "撤销")
    assert run(app, app.db.create(), "求NDVI", [scene(labels=("", ""))])["pending"]
    exported = root / "deliverables" / "留存.csv"
    exported.write_text("export", encoding="utf8")
    raw = tmp_path / "原始数据.csv"
    raw.write_bytes(b"raw")
    snapshot = app.records()
    assert snapshot["chats"] == snapshot["versions"] == snapshot["datasets"] == 2
    assert snapshot["pending"] == 1
    assert app.db.read(key)["current"] == result
    with pytest.raises(Issue, match="denied"):
        app.records("x")
    with pytest.raises(Issue, match="denied"):
        app.records(snapshot["ticket"])
    approval = app.records()
    assert app.records(approval["ticket"]) == {"cleared": 2, "checkpointPending": False}
    with pytest.raises(Issue, match="denied"):
        app.records(approval["ticket"])
    with closing(app.db.connect()) as db:
        for name in TABLES:
            assert db.execute(f"SELECT count(*) FROM {name}").fetchone()[0] == 0
        assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    assert not (root / "project.db-wal").exists()
    assert MARKER.encode() not in app.db.path.read_bytes()
    assert raw.read_bytes() == b"raw" and exported.read_bytes() == b"export"
    reopened = Service(Project(root))
    assert reopened.db.chats() == []
    assert run(reopened, reopened.db.create(), "求NDVI", [scene()])["current"]["version"] == 1


def test_K01_09_busy_or_changed_cannot_clear(tmp_path):
    app = Service(Project(tmp_path / "测试.smartapp"))
    key = app.db.create()
    before = app.records()
    run(app, key, "用示例数据试试")
    with pytest.raises(Issue, match="records_changed"):
        app.records(before["ticket"])
    approval = app.records()
    app.jobs[key] = object()
    with pytest.raises(Issue, match="records_busy"):
        app.records(approval["ticket"])
    app.jobs.clear()
    assert app.db.read(key)["current"]["version"] == 1
    target = ProjectRef(app.db.path, key)
    assert execute("project.clear", {}, [], workspace=target).error == "denied"
    assert execute("project.clear", {"confirmed": True}, [], workspace=target).error == "params"


def test_K01_09_transaction_rolls_back(tmp_path):
    app = Service(Project(tmp_path / "取消.smartapp"))
    key = app.db.create()
    run(app, key, "用示例数据试试")
    with closing(sqlite3.connect(app.db.path)) as db:
        db.execute(
            "CREATE TRIGGER abort_delete BEFORE DELETE ON chats BEGIN SELECT RAISE(ABORT,'x'); END"
        )
    ticket = app.records()["ticket"]
    with pytest.raises(Issue, match="integrity"):
        app.records(ticket)
    assert app.db.read(key)["current"]["version"] == 1
    assert app.db.lineage(key, 1)[0]["sources"]


def test_K01_09_authenticated_once(tmp_path):
    api = create_app(tmp_path, "http://testserver", "local-only")
    svc = api.state.service
    run(svc, svc.db.create(), "用示例数据试试")
    auth = {"authorization": "Bearer local-only", "origin": "http://testserver"}
    with TestClient(api) as client:
        review = "/api/records/review"
        clear = "/api/records/clear"
        assert client.post(review).status_code == 403
        payload = {"ticket": client.post(review, headers=auth).json()["ticket"]}
        assert client.post(clear, json=payload).status_code == 403
        assert client.post(clear, json=payload | {"folder": "other"}, headers=auth).status_code == 422
        assert client.post(clear, json=payload, headers=auth).json()["cleared"] == 1
        assert client.post(clear, json=payload, headers=auth).status_code == 409
