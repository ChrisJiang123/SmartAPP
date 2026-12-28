"""Only publish a migrated database when all rows can be upgraded successfully."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_lineage import run


def previous(root: Path) -> Path:
    app = Service(Project(root / "first.smartapp"))
    chat = app.db.create()
    run(app, chat, "用示例数据试试")
    path = root / "project.smartapp"
    app.db.path.rename(path)
    return path


def state(root):
    return {p.name: p.read_bytes() for p in root.glob("project.smartapp*")}


def test_K01_01_K01_04_closed_source_does_not_grow_wal(tmp_path):
    legacy = previous(tmp_path)
    before = state(tmp_path)
    dest = tmp_path / "新目录.smartapp"
    adopted = Project(dest, legacy=legacy)
    assert len(adopted.chats()) == 1 and state(tmp_path) == before
    assert len(before) == 1
    key = adopted.chats()[0]["id"]
    assert adopted.read(key)["current"]["version"] == 1
    assert adopted.lineage(key, 1)[0]["command"] == "gis.near"


def test_K01_01_live_source_includes_committed_wal(tmp_path):
    legacy = previous(tmp_path)
    with closing(sqlite3.connect(legacy)) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("UPDATE chats SET label='刚保存的对话'")
        writer.commit()
        assert Path(str(legacy) + "-wal").exists()
        dest = Project(tmp_path / "目标.smartapp", legacy=legacy)
        assert dest.chats()[0]["label"] == "刚保存的对话"
        assert writer.execute("SELECT label FROM chats").fetchone() == ("刚保存的对话",)


@pytest.mark.parametrize("damage", ["non_db", "bad_input", "missing_column", "other_db"])
def test_K01_01_K01_09_failed_upgrade_is_retryable(tmp_path, damage):
    legacy = previous(tmp_path)
    valid = legacy.read_bytes()
    if damage == "non_db":
        legacy.write_bytes(b"not a project")
    else:
        with closing(sqlite3.connect(legacy)) as db, db:
            if damage == "bad_input":
                db.execute("DELETE FROM source_hashes")
                db.execute("UPDATE inputs SET files='{'")
            elif damage == "other_db":
                db.execute("DROP TABLE chats")
            else:
                db.execute("ALTER TABLE chats RENAME COLUMN entries TO other")
    before = state(tmp_path)
    dest = tmp_path / "恢复.smartapp"
    with pytest.raises(Issue, match="integrity"):
        Project(dest, legacy=legacy)
    assert state(tmp_path) == before
    assert not any(p.is_file() for p in dest.rglob("*"))
    legacy.write_bytes(valid)
    assert len(Project(dest, legacy=legacy).chats()) == 1
