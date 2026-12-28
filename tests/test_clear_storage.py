"""Check managed storage after clearing large, branched and pending conversations."""

import json
import tempfile
from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.records import TABLES
from sa_tools.retention import Retention, RetentionChoice
from test_change import demo
from test_lineage import run
from test_ndvi import scene
from test_retention import older
from test_uncovered import dataset


def populate(app):
    ids = [app.db.create() for _ in range(3)]
    first, pair, hidden = ids
    point, area = dataset()
    source = json.loads(area.content)
    source["features"][0]["id"] = "STALE-314159265"
    area.content = json.dumps(source)
    area.name = "obsolete-input.geojson"
    current = run(app, first, "半径10米缓冲区", [point, area])["current"]
    assert current
    vector = run(app, first, "导出未覆盖面")["current"]["gpkgId"]
    run(app, first, "撤销")
    renamed = run(app, first, "改成20米")["current"]
    assert renamed["parent"] == 1 and renamed["version"] == 3
    source_hash = app.db.lineage(first, 1)[0]["sources"][-1]["sha256"]
    raster = run(app, pair, "比较两期影像，第1波段，阈值5", demo())["current"]["rasterId"]
    run(app, pair, "把标题改成待移除的双期图")
    run(app, pair, "撤销")
    other = scene(labels=("", ""))
    other.name = "pending-attachment.tif"
    pending = run(app, hidden, "求NDVI", [other])["pending"]
    assert pending
    return [
        *ids,
        pending,
        vector,
        raster,
        source_hash,
        "STALE-314159265",
        "obsolete-input.geojson",
        "pending-attachment.tif",
        "待移除的双期图",
    ]


@pytest.mark.parametrize("expire", [True, False])
def test_K01_09_no_project_or_temporary_residue(tmp_path, expire, monkeypatch):
    scratch = tmp_path / "本机临时目录"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    folder = tmp_path / "测试.smartapp"
    app = Service(Project(folder))
    tokens = [v.encode() for v in populate(app)]
    output = folder / "deliverables" / "保留.csv"
    output.write_text("独立导出", encoding="utf8")
    if expire:
        for chat in app.db.chats():
            older(app.db.path, chat["id"], 31)
    original = app.db.path.read_bytes()
    assert all(marker in original for marker in tokens)
    if expire:
        Retention(app.db.path).configure(RetentionChoice(days=30, confirmed=True))
        assert Retention(app.db.path).status() == {"days": 30, "removed": 3, "failed": False}
    else:
        approval = app.records()
        assert app.records(approval["ticket"]) == {"cleared": 3, "checkpointPending": False}
    assert not app.jobs and not list(scratch.iterdir())
    assert output.read_text(encoding="utf8") == "独立导出"
    for path in folder.rglob("*"):
        if path.is_file() and path != output:
            assert path == app.db.path
            raw = path.read_bytes()
            assert not [i for i, m in enumerate(tokens) if m in raw]
    reopened = Project(folder)
    with closing(reopened.connect()) as db:
        assert db.execute("PRAGMA quick_check").fetchall()[0][0] == "ok"
        assert all(db.execute(f"SELECT count(*) FROM {name}").fetchone()[0] == 0 for name in TABLES)
    assert not reopened.chats()


def test_K01_09_report_compaction_failure():
    import sqlite3

    from sa_tools.records import checkpoint_pending

    class Unavailable:
        def execute(self, statement):
            assert statement == "VACUUM"
            raise sqlite3.OperationalError("full")

    assert checkpoint_pending(Unavailable())
