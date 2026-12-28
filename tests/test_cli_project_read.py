"""Keep SQLite locking for live sessions and leave closed projects untouched."""

import sqlite3
from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools import cli
from sa_tools.project import Project
from sa_tools.registry import execute
from test_lineage import run


def test_K03_06_project_with_pending_wal(tmp_path):
    path = tmp_path / "活动.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    with closing(sqlite3.connect(app.db.path)) as live:
        live.execute("SELECT * FROM chats").fetchall()
        initial = app.db.path.read_bytes()
        run(app, key, "用示例数据试试")
        assert app.db.path.read_bytes() == initial
        with cli.project_reader(app.db.path, key) as ref:
            assert ref.path == app.db.path
            result = execute("project.lineage", {}, [], workspace=ref)
            assert result.result["lineage"][0]["version"] == 1


def test_K03_06_snapshot_cleaned_on_error_and_change(tmp_path, monkeypatch):
    app = Service(Project(tmp_path / "临时.smartapp"))
    key = app.db.create()
    run(app, key, "用示例数据试试")
    with pytest.raises(ValueError), cli.project_reader(app.db.path, key) as ref:
        copy = ref.path
        assert copy != app.db.path and copy.read_bytes() == app.db.path.read_bytes()
        raise ValueError
    assert not copy.exists()
    real_copy = cli.copyfile

    def change(src, dest):
        real_copy(src, dest)
        run(app, key, "改成800米")

    monkeypatch.setattr(cli, "copyfile", change)
    with pytest.raises(Issue, match="integrity"), cli.project_reader(app.db.path, key):
        pytest.fail("mixed snapshot")
    assert app.state(key)["current"]["version"] == 2
