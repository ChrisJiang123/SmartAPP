"""Read the original batch and its references unambiguously after a transfer."""

import json
import sqlite3
from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_archive import sample_zip
from test_lineage import run
from test_project_upgrade import previous, state


@pytest.mark.parametrize("table,field", [("inputs", "files"), ("source_hashes", "sources")])
@pytest.mark.parametrize("fault", ["duplicate", "escaped", "inner", "invalid"])
def test_K01_04_K01_05_K18_03_ambiguous_saved_file_stops_reuse(tmp_path, table, field, fault):
    path = tmp_path / "批次复核.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    original = run(app, key, "离水源500米以内的地块有哪些", [sample_zip()])["current"]
    batch = original["dataset"]
    ref = ProjectRef(app.db.path, key)
    assert ref.checked_version(1)[0] == 1
    with closing(sqlite3.connect(app.db.path)) as db, db:
        raw = db.execute(f"SELECT {field} FROM {table} WHERE id=?", (batch,)).fetchone()[0]
        if fault == "duplicate":
            changed = raw.replace("{", '{"name":"另一层",', 1)
        elif fault == "escaped":
            changed = raw.replace("{", r'{"na\u006de":"另一层",', 1)
        elif fault == "inner":
            changed = raw.replace('"member":', '"member":"另一份","member":', 1)
        else:
            changed = "{"
        assert changed != raw
        if fault != "invalid":
            assert json.loads(changed) == json.loads(raw)
        db.execute(f"UPDATE {table} SET {field}=? WHERE id=?", (changed, batch))
    copy = Service(Project(path))
    with pytest.raises(Issue, match="integrity"):
        copy.db.files(batch)
    for cmd in ["project.audit", "project.lineage"]:
        assert execute(cmd, {}, [], workspace=ref).error == "integrity"
    with pytest.raises(Issue, match="integrity"):
        ref.checked_version(1)
    assert run(copy, key, "改成800米")["current"] == original
    with closing(sqlite3.connect(app.db.path)) as db:
        assert db.execute(f"SELECT {field} FROM {table} WHERE id=?", (batch,)).fetchone()[0] == changed
        assert db.execute("SELECT COUNT(*) FROM versions").fetchone()[0] == 1


def test_K01_04_K01_09_do_not_adopt_conflicting_input(tmp_path):
    before = previous(tmp_path)
    with closing(sqlite3.connect(before)) as db, db:
        db.execute("DELETE FROM source_hashes")
        raw = db.execute("SELECT files FROM inputs").fetchone()[0]
        db.execute("UPDATE inputs SET files=?", (raw.replace("{", '{"content":"other",', 1),))
    unchanged = state(tmp_path)
    dest = tmp_path / "新目录.smartapp"
    with pytest.raises(Issue, match="integrity"):
        Project(dest, legacy=before)
    assert state(tmp_path) == unchanged
    assert not (dest / "project.db").exists()


def test_K01_04_source_size_is_an_integer_count(tmp_path):
    app = Service(Project(tmp_path / "来源.smartapp"))
    key = app.db.create()
    current = run(app, key, "用示例数据试试")["current"]
    batch = current["dataset"]
    with closing(sqlite3.connect(app.db.path)) as db, db:
        refs = json.loads(
            db.execute("SELECT sources FROM source_hashes WHERE id=?", (batch,)).fetchone()[0]
        )
        refs[0]["bytes"] = float(refs[0]["bytes"])
        db.execute("UPDATE source_hashes SET sources=? WHERE id=?", (json.dumps(refs), batch))
    with pytest.raises(Issue, match="integrity"):
        app.db.files(batch)
