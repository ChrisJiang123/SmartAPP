"""Never attach an already corrupt cached layer to a new computation."""

import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec import zh
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_change import pair
from test_lineage import run
from test_ndvi import scene
from test_uncovered import dataset


@pytest.mark.parametrize("kind", ["ndvi", "change", "buffer"])
def test_K01_04_K01_05_K18_03_no_duplicate_corrupt_layer(tmp_path, kind):
    db = Project(tmp_path / "重用.smartapp")
    app = Service(db)
    k = db.create()
    if kind == "ndvi":
        files = [scene()]
        command = "求NDVI"
    elif kind == "change":
        files = pair()
        command = "比较两期影像，第1波段，阈值5"
    else:
        files = dataset()
        command = "半径10米缓冲区，导出未覆盖面"
    table = "vector_exports" if kind == "buffer" else "rasters"
    first = run(app, k, command, files)["current"]
    assert first and first["analysis"] == kind
    other = db.create()
    prior = run(app, other, "半径25米缓冲区", dataset())["current"]
    last = run(app, other, "改成50米")["current"]
    assert run(app, other, "撤销")["current"] == prior
    with sqlite3.connect(db.path) as sql:
        raw = sql.execute(f"SELECT content FROM {table}").fetchone()[0]
        sql.execute(f"UPDATE {table} SET content=?", (raw[:-1] + bytes([raw[-1] ^ 1]),))
        count = sql.execute("SELECT count(*) FROM inputs").fetchone()[0]
    bad = run(app, other, command, files)
    assert bad["current"] == prior and not bad["pending"]
    assert bad["entries"][-1]["answer"] == zh.ERRORS["integrity"]
    assert "version" not in bad["entries"][-1] and "layerStamp" not in bad["entries"][-1]
    assert run(app, other, "重做")["current"] == last
    with sqlite3.connect(db.path) as sql:
        assert sql.execute("SELECT count(*) FROM inputs").fetchone()[0] == count
        sql.execute(f"UPDATE {table} SET content=?", (raw,))
    good = run(app, other, command, files)["current"]
    assert good["version"] == 3 and good["analysis"] == kind
    assert not execute("project.audit", {}, [], workspace=ProjectRef(db.path, other)).error
    with sqlite3.connect(db.path) as sql:
        assert sql.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 1
