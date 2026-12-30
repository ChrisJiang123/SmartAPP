"""The final conversation cannot point to an incomplete, changed or reclassified batch."""

from contextlib import closing

import pytest
from sa_spec.models import File, Issue
from sa_tools.project import ChatPosition
from test_project_commit import install_fault, restore, snapshot, start


@pytest.mark.parametrize(
    "event,body",
    [
        ("BEFORE INSERT ON inputs", "SELECT RAISE(IGNORE)"),
        ("BEFORE INSERT ON source_hashes", "SELECT RAISE(IGNORE)"),
        ("AFTER UPDATE ON chats", "UPDATE inputs SET files='[]' WHERE id=NEW.pending"),
        ("AFTER UPDATE ON chats", "UPDATE inputs SET demo=1 WHERE id=NEW.pending"),
        ("AFTER UPDATE ON chats", "UPDATE inputs SET demo=NULL WHERE id=NEW.pending"),
        ("AFTER UPDATE ON chats", "UPDATE inputs SET files=CAST(files AS BLOB) WHERE id=NEW.pending"),
        ("AFTER UPDATE ON chats", "UPDATE source_hashes SET sources='[]' WHERE id=NEW.pending"),
        ("AFTER UPDATE ON chats", "DELETE FROM inputs WHERE id=NEW.pending"),
        ("AFTER UPDATE ON chats", "DELETE FROM source_hashes WHERE id=NEW.pending"),
        (
            "AFTER UPDATE ON chats",
            "UPDATE inputs SET files=replace(files,'末尾','末位') WHERE id=NEW.pending",
        ),
    ],
)
def test_K01_04_K18_03_pending_batch_committed_only_with_exact_input(tmp_path, event, body):
    project, key, state = start(tmp_path)
    before = snapshot(project)
    install_fault(project, event, body)
    files = [File(name="地块.geojson", content="图形📌" * 131072 + "末尾")]
    expected = ChatPosition.from_state(state)
    entry = {"user": "检查数据", "answer": "请选择"}
    with pytest.raises(Issue, match="integrity"):
        project.save(key, entry.copy(), expected=expected, files=files, pending=True)
    assert snapshot(project) == before
    restore(project)
    project.save(key, entry.copy(), expected=expected, files=files, pending=True)
    with closing(project.connect()) as db:
        dataset = db.execute("SELECT pending FROM chats WHERE id=?", (key,)).fetchone()[0]
    assert project.files(dataset) == (files, False)


@pytest.mark.parametrize("codec", ["UTF-8", "UTF-16le", "UTF-16be"])
def test_K01_04_K18_03_reopen_project_in_its_existing_storage_encoding(tmp_path, codec):
    import sqlite3

    from sa_tools.project import Project

    root = tmp_path / "转移的项目.smartapp"
    root.mkdir()
    with closing(sqlite3.connect(root / "project.db")) as db, db:
        db.execute(f"PRAGMA encoding='{codec}'")
        db.execute("CREATE TABLE inputs(id TEXT PRIMARY KEY, files TEXT, demo INTEGER)")
    project = Project(root)
    key = project.create()
    with closing(project.connect()) as db:
        assert db.execute("PRAGMA encoding").fetchone()[0] == codec
    files = [File(name="测量.geojson", content="图层📐")]
    project.save(
        key,
        {"user": "这份数据", "answer": "请补充"},
        expected=ChatPosition(0, 0, None),
        files=files,
        pending=True,
    )
    assert project.files(project.read(key)["pending"]) == (files, False)
