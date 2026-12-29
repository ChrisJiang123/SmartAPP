"""An unsuccessful restore must leave both the current view and redo queue intact."""

import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec import zh
from test_layer_binding import history, read
from test_lineage import run


def queue(project, key):
    with sqlite3.connect(project.path) as db:
        return db.execute("SELECT seq,num FROM redo WHERE chat=? ORDER BY seq", (key,)).fetchall()


@pytest.mark.parametrize("kind,n", [("ndvi", 2), ("change", 2), ("buffer", 3)])
@pytest.mark.parametrize("action", ["撤销", "重做"])
@pytest.mark.parametrize("failure", ["file", "record"])
def test_K03_04_K01_05_restore_verifies_target_before_changing_head(tmp_path, kind, n, action, failure):
    db, key = history(tmp_path, kind)
    app = Service(db)
    if action == "重做":
        run(app, key, "撤销")
    current = app.state(key)["current"]
    previous = queue(db, key)
    target = n if action == "重做" else n - 1
    saved = read(db, key, target, kind)
    table, field = ("vector_exports", "gpkgId") if kind == "buffer" else ("rasters", "rasterId")
    digest = db.read(key, target)["current"][field]
    with sqlite3.connect(db.path) as conn:
        record = conn.execute(
            "SELECT result FROM versions WHERE chat=? AND num=?", (key, target)
        ).fetchone()[0]
        if failure == "file":
            conn.execute(f"UPDATE {table} SET content=x'1234' WHERE sha256=?", (digest,))
        else:
            conn.execute(
                "UPDATE versions SET result=json_set(result,'$.count',10000001) WHERE chat=? AND num=?",
                (key, target),
            )
    state = run(Service(db), key, action)
    assert state["current"] == current
    assert state["entries"][-1]["answer"] == zh.ERRORS["integrity"]
    assert "version" not in state["entries"][-1]
    assert queue(db, key) == previous
    with sqlite3.connect(db.path) as conn:
        conn.execute("UPDATE versions SET result=? WHERE chat=? AND num=?", (record, key, target))
        conn.execute(f"UPDATE {table} SET content=? WHERE sha256=?", (saved, digest))
    assert run(Service(db), key, action)["current"]["version"] == target


@pytest.mark.parametrize("fault", [0, 1, 3, 99])
def test_K03_04_K07_15_redo_cannot_jump_a_generation(tmp_path, fault):
    db, key = history(tmp_path, "buffer")
    app = Service(db)
    run(app, key, "撤销")
    run(app, key, "撤销")
    with sqlite3.connect(db.path) as conn:
        conn.execute(
            "UPDATE redo SET num=? WHERE seq=(SELECT max(seq) FROM redo WHERE chat=?)", (fault, key)
        )
    previous = queue(db, key)
    state = run(app, key, "重做")
    assert state["entries"][-1]["answer"] == zh.ERRORS["integrity"]
    assert state["current"]["version"] == 1
    assert queue(db, key) == previous


def test_K03_04_K01_05_undo_cannot_restore_damaged_inputs(tmp_path):
    db, key = history(tmp_path, "ndvi")
    dataset = db.read(key, 1)["current"]["dataset"]
    with sqlite3.connect(db.path) as conn:
        conn.execute("UPDATE inputs SET files='[]' WHERE id=?", (dataset,))
    after = run(Service(db), key, "撤销")
    assert after["current"]["version"] == 2 and not queue(db, key)
    assert after["entries"][-1]["answer"] == zh.ERRORS["integrity"]
