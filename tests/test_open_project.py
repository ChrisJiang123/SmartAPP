"""Explicit desktop projects must not import preferences or inherit automatic deletion."""

import json
import os
import shutil
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.retention import Retention, RetentionChoice
from test_lineage import run
from test_retention import older
from test_uncovered import dataset

URL = "http://testserver"
AUTH = {"authorization": "Bearer test", "origin": URL}


def test_K01_01_K01_05_K01_09_move_and_continue(tmp_path):
    home = tmp_path / "本机设置"
    home.mkdir()
    original = tmp_path / "原始.smartapp"
    before = Service(Project(original))
    k = before.db.create()
    first = run(before, k, "半径10米缓冲区", dataset())["current"]
    older(before.db.path, k, 35)
    moved = shutil.copytree(original, tmp_path / "异地" / "甲 乙.smartapp")
    # Even a retention setting bound to the copy must never be loaded from its parent.
    foreign = Retention(moved / "project.db")
    foreign.configure(RetentionChoice(days=1, confirmed=True))
    legacy = foreign.path.read_bytes()
    (moved.parent / "preferences.json").write_text("[]")
    default = create_app(home, URL, "test")
    default.state.service.db.create()
    Retention(default.state.service.db.path).configure(RetentionChoice(days=2, confirmed=True))
    app = create_app(home, URL, "test", project=moved)
    with TestClient(app, headers=AUTH) as c:
        assert c.get("/api/project").json() == {"name": "甲 乙"}
        assert c.get("/api/records/retention").json() == {"days": None, "failed": False, "removed": 0}
        assert c.post("/api/records/retention", json={"days": 90, "confirmed": True}).is_success
    svc = app.state.service
    assert svc.state(k)["current"] == first
    assert run(svc, k, "改成20米")["current"]["version"] == 2
    assert run(svc, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 2
    assert before.state(k)["current"] == first
    assert foreign.path.read_bytes() == legacy
    assert len(default.state.service.db.chats()) == 1
    assert json.loads((home / "retention.json").read_bytes())["days"] == 2
    reopened = create_app(home, URL, "test", project=moved)
    with TestClient(reopened, headers=AUTH) as c:
        assert c.get("/api/records/retention").json()["days"] == 90
        assert c.get("/api/project", headers={"authorization": "Bearer other"}).status_code == 403


@pytest.mark.parametrize(
    "bad", ["absent", "blank", "suffix", "trigger", "other", "hardlink", "missing", "redirect"]
)
def test_K01_01_refuse_invalid_desktop_projects(tmp_path, bad, monkeypatch):
    dest = tmp_path / ("example" if bad == "suffix" else "example.smartapp")
    db = dest / "project.db"
    if bad == "blank":
        dest.mkdir()
    elif bad != "absent":
        Project(dest)
        if bad == "trigger":
            with closing(sqlite3.connect(db)) as conn:
                conn.execute("CREATE TRIGGER extra AFTER INSERT ON chats BEGIN SELECT 1; END")
        if bad == "other":
            db.unlink()
            with closing(sqlite3.connect(db)) as conn:
                conn.execute("CREATE TABLE sample(label)")
        if bad == "hardlink":
            os.link(db, tmp_path / "shared")
        if bad == "missing":
            (dest / "agents").rmdir()
        if bad == "redirect":
            monkeypatch.setattr(type(dest), "is_junction", lambda p: p == dest / "data")
    original = db.read_bytes() if db.exists() else None
    with pytest.raises(Issue):
        create_app(tmp_path, URL, "test", project=dest)
    assert (db.read_bytes() if db.exists() else None) == original
    assert dest.exists() == (bad != "absent")
    assert not (tmp_path / "SmartApp.smartapp").exists()


def test_K01_01_desktop_keeps_committed_pages_in_closed_copy(tmp_path):
    source = tmp_path / "source.smartapp"
    project = Project(source)
    with closing(project.connect()) as host:
        host.execute("PRAGMA journal_mode=WAL")
        host.execute("PRAGMA wal_autocheckpoint=0")
        host.execute("BEGIN")
        host.execute("INSERT INTO chats(id,label,touched) VALUES ('a','未合并',100)")
        host.commit()
        assert (source / "project.db-wal").stat().st_size > 0
        moved = shutil.copytree(source, tmp_path / "copy.smartapp")
    app = create_app(tmp_path, URL, "local", project=moved)
    assert app.state.service.db.chats()[0]["label"] == "未合并"
