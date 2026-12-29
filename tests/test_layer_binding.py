"""A valid stored file from a different version is not the requested layer."""

import json
import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_change import pair
from test_lineage import run
from test_ndvi import scene
from test_uncovered import dataset


def history(tmp_path, kind):
    folder = tmp_path / "图层.smartapp"
    svc = Service(Project(folder))
    k = svc.db.create()
    if kind == "ndvi":
        run(svc, k, "求NDVI", [scene()])
        run(svc, k, "求NDVI", [scene(red=[[2, 5], [6, 3]])])
    elif kind == "change":
        run(svc, k, "比较两期影像，第1波段，阈值5", pair())
        run(svc, k, "阈值改成4")
    else:
        run(svc, k, "半径10米缓冲区", dataset())
        run(svc, k, "导出未覆盖面")
        run(svc, k, "半径改成25米")
    return Project(folder), k


def read(db, k, n, kind):
    if kind == "buffer":
        return db.uncovered(k, n)
    return db.raster(k, n, archive=kind == "change")


@pytest.mark.parametrize(
    "kind,start,field", [("ndvi", 1, "rasterId"), ("change", 1, "rasterId"), ("buffer", 2, "gpkgId")]
)
def test_K01_05_K18_03_reject_intact_layer_from_other_version(tmp_path, kind, start, field):
    project, k = history(tmp_path, kind)
    ref = ProjectRef(project.path, k)
    first = read(project, k, start, kind)
    assert first != read(project, k, start + 1, kind)
    assert not execute("project.audit", {}, [], workspace=ref).error
    with sqlite3.connect(project.path) as db:
        db.execute(
            f"""UPDATE versions SET result=json_set(result,'$.{field}',
            (SELECT json_extract(result,'$.{field}') FROM versions WHERE chat=? AND num=?))
            WHERE chat=? AND num=?""",
            (k, start, k, start + 1),
        )
    assert execute("project.audit", {}, [], workspace=ref).error == "integrity"
    assert execute("project.lineage", {}, [], workspace=ref).error == "integrity"
    with pytest.raises(Issue, match="integrity"):
        read(project, k, start + 1, kind)
    assert read(project, k, start, kind) == first


def test_K01_05_K18_03_renames_and_detached_layers_remain_scoped(tmp_path):
    db, k = history(tmp_path, "ndvi")
    app = Service(db)
    raw = db.raster(k, 1)
    run(app, k, "撤销")
    run(app, k, "标题改为绿度")
    assert db.raster(k, 3) == raw
    assert run(app, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 3
    with sqlite3.connect(db.path) as conn:
        entries = json.loads(conn.execute("SELECT entries FROM chats WHERE id=?", (k,)).fetchone()[0])
        assert sum("layerStamp" in entry for entry in entries) == 3
        for entry in entries:
            entry.pop("layerStamp", None)
        conn.execute("UPDATE chats SET entries=? WHERE id=?", (json.dumps(entries), k))
    assert db.raster(k, 3) == raw
    assert run(app, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 3
