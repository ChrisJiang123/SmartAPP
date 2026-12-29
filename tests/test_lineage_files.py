"""Verify linked geometry and raster files along the requested history only."""

import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_layer_binding import history
from test_lineage import run


@pytest.mark.parametrize("kind", ["change", "ndvi", "buffer"])
@pytest.mark.parametrize("fault", ["missing", "changed"])
def test_K01_05_K18_03_selected_path_does_not_accept_broken_file(tmp_path, kind, fault):
    project, key = history(tmp_path, kind)
    ref = ProjectRef(project.path, key)
    version = 3 if kind == "buffer" else 2
    table, field = ("vector_exports", "gpkgId") if kind == "buffer" else ("rasters", "rasterId")
    digest = project.read(key, version)["current"][field]
    with sqlite3.connect(project.path) as db:
        if fault == "missing":
            db.execute(f"DELETE FROM {table} WHERE sha256=?", (digest,))
        else:
            db.execute(f"UPDATE {table} SET content=x'0102' WHERE sha256=?", (digest,))
    assert execute("project.lineage", {}, [], workspace=ref).error == "integrity"
    with pytest.raises(Issue, match="integrity"):
        ref.checked_version(version)
    # Stop the walk at the requested ancestor. Its intact file can still be used.
    prior = version - 1
    assert not execute("project.lineage", {"version": prior}, [], workspace=ref).error
    assert ref.checked_version(prior)[0] == prior


@pytest.mark.parametrize("kind", ["change", "ndvi", "buffer"])
def test_K01_05_K18_03_renames_share_one_blob_read_per_chain(tmp_path, kind, monkeypatch):
    project, key = history(tmp_path, kind)
    ref = ProjectRef(project.path, key)
    source = project.read(key)["current"]
    svc = Service(project)
    for title in ("一期", "二期", "三期"):
        run(svc, key, "标题改成" + title)
    latest = project.read(key)["current"]
    assert latest["version"] == source["version"] + 3
    statements = []
    original = sqlite3.connect

    def traced(*args, **kwargs):
        db = original(*args, **kwargs)
        db.set_trace_callback(statements.append)
        return db

    monkeypatch.setattr(sqlite3, "connect", traced)
    assert ref.checked_version(None)[0] == latest["version"]
    assert len([s for s in statements if "SELECT rowid FROM" in s]) == 2
    assert not any("SELECT content FROM" in s for s in statements)
