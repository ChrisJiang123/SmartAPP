"""The desktop's idle WAL connection must never keep a read snapshot or a lock."""

import shutil
from contextlib import closing

import pytest
from sa_tools.open_project import open_existing
from sa_tools.project import Project
from test_lineage import run
from test_zonal_lookup import zone_map


def journal(project):
    return project.path.with_name("project.db-wal")


def test_K01_01_K01_05_K03_04_independent_connections_and_closed_copy(tmp_path):
    app, key, first = zone_map(tmp_path / "初次打开.smartapp")
    db = app.db
    assert not journal(db).exists()
    with db.desktop_session():
        assert journal(db).exists()
        second = run(app, key, "阈值改成4")["current"]
        assert second["version"] == 2
        # No inherited connection state, shared transaction or pinned WAL reader.
        other = Project(db.path.parent)
        assert other.read(key, strict_result=True)["current"] == second
        with closing(other.connect()) as writer:
            assert writer.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
            assert not writer.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
        assert run(app, key, "撤销")["current"] == first
        assert other.read(key, strict_result=True)["current"] == first
        assert journal(db).exists()
    assert not journal(db).exists()
    moved = tmp_path / "异地复查.smartapp"
    shutil.copytree(db.path.parent, moved)
    assert open_existing(moved).read(key, strict_result=True)["current"] == first
    assert run(app, key, "重做")["current"] == second


def test_K01_01_release_each_owner_even_on_exceptions(tmp_path):
    project = Project(tmp_path / "两个窗口.smartapp")
    with project.desktop_session():
        with pytest.raises(RuntimeError, match="test"), project.desktop_session():
            chat = project.create()
            raise RuntimeError("test")
        assert journal(project).exists()
        assert project.chats()[0]["id"] == chat
    assert not journal(project).exists()
    assert project.chats()[0]["id"] == chat
