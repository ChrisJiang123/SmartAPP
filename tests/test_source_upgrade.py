"""Only projects older than the original reference table need their first source list."""

import sqlite3
from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.open_project import open_existing
from sa_tools.project import Project
from test_lineage import run
from test_project_upgrade import previous, state


@pytest.mark.parametrize("alter", [False, True])
def test_K01_04_K18_03_reopen_preserves_missing_source_and_other_chat(tmp_path, alter):
    p = tmp_path / "原件检查.smartapp"
    app = Service(Project(p))
    k = app.db.create()
    record = run(app, k, "用示例数据试试")["current"]
    other = app.db.create()
    valid = run(app, other, "用示例数据试试")["current"]
    batch = record["dataset"]
    with closing(app.db.connect()) as db, db:
        db.execute("DELETE FROM source_hashes WHERE id=?", (batch,))
        if alter:
            db.execute(
                "UPDATE inputs SET files=json_set(files,'$[0].name','其他.geojson') WHERE id=?", (batch,)
            )
    for reopened in [open_existing(p), Project(p)]:
        with pytest.raises(Issue, match="integrity"):
            reopened.files(batch)
        with pytest.raises(Issue, match="integrity"):
            reopened.lineage(k, 1)
        with closing(reopened.connect()) as db:
            assert (
                db.execute("SELECT COUNT(*) FROM source_hashes WHERE id=?", (batch,)).fetchone()[0] == 0
            )
        assert reopened.read(other, 1, review=True)["current"] == valid
        assert reopened.files(valid["dataset"])[0]
        assert run(Service(reopened), k, "改成800米")["current"] == record


@pytest.mark.parametrize("damage", ["missing", "changed", "table"])
def test_K01_04_K01_09_no_automatic_replacement_during_copy(tmp_path, damage):
    legacy = previous(tmp_path)
    with closing(sqlite3.connect(legacy)) as db, db:
        db.execute(
            {
                "missing": "DELETE FROM source_hashes",
                "changed": "UPDATE source_hashes SET sources='[]'",
                "table": "DROP TABLE source_hashes",
            }[damage]
        )
    original = state(tmp_path)
    dest = tmp_path / "外部副本.smartapp"
    with pytest.raises(Issue, match="integrity"):
        Project(dest, legacy=legacy)
    assert not (dest / "project.db").exists() and state(tmp_path) == original


@pytest.mark.parametrize("isolated_copy", [False, True])
def test_K01_01_K01_04_before_hashes_only_the_initial_upgrade_populates(tmp_path, isolated_copy):
    legacy = previous(tmp_path)
    with closing(sqlite3.connect(legacy)) as db, db:
        for table in ("source_hashes", "actions", "redo", "vector_exports", "rasters"):
            db.execute(f"DROP TABLE {table}")
        chat, batch = db.execute("SELECT chat,dataset FROM versions").fetchone()
    dest = tmp_path / "早期项目.smartapp"
    if isolated_copy:
        first = Project(dest, legacy=legacy)
    else:
        dest.mkdir()
        (dest / "project.db").write_bytes(legacy.read_bytes())
        first = Project(dest)
    assert first.files(batch)[0] and first.lineage(chat, 1)
    with closing(first.connect()) as db, db:
        db.execute("DELETE FROM source_hashes")
    with pytest.raises(Issue, match="integrity"):
        Project(dest).files(batch)


def test_K01_09_first_reference_generation_can_retry_after_failure(tmp_path):
    path = tmp_path / "需要恢复.smartapp"
    project = Project(path)
    app = Service(project)
    chat = project.create()
    batch = run(app, chat, "用示例数据试试")["current"]["dataset"]
    with closing(project.connect()) as db, db:
        for table in ("source_hashes", "actions", "redo", "vector_exports", "rasters"):
            db.execute(f"DROP TABLE {table}")
        raw = db.execute("SELECT files FROM inputs WHERE id=?", (batch,)).fetchone()[0]
        db.execute("UPDATE inputs SET files='{' WHERE id=?", (batch,))
    with pytest.raises(Issue, match="integrity"):
        Project(path)
    with closing(project.connect()) as db, db:
        assert {r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")} == {
            "chats",
            "inputs",
            "versions",
        }
        db.execute("UPDATE inputs SET files=? WHERE id=?", (raw, batch))
    assert Project(path).files(batch)[0]
