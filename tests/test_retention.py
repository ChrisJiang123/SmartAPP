import json
import sqlite3
import time
from contextlib import closing

from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from sa_tools.retention import Retention, RetentionChoice
from test_change import pair
from test_lineage import run
from test_ndvi import scene

DAY = 86400 * 10**9


def older(db_path, key, age):
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("UPDATE chats SET touched=? WHERE id=?", (time.time_ns() - age * DAY, key))


def test_K01_09_expire_only_inactive_chats_and_unused_copies(tmp_path):
    app = Service(Project(tmp_path / "当前.smartapp"))
    old, new, pending = [app.db.create() for _ in range(3)]
    for key in (old, new):
        run(app, key, "比较两期影像，第1波段，阈值5", pair())
        run(app, key, "阈值改为4")
        run(app, key, "撤销")
    assert run(app, pending, "求NDVI", [scene(labels=("", ""))])["pending"]
    shared = app.db.raster(new, 2, archive=True)
    older(app.db.path, old, 35)
    older(app.db.path, new, 27)
    review = Retention(app.db.path)
    assert review.status()["days"] is None and len(app.db.chats()) == 3
    review.configure(RetentionChoice(days=30, confirmed=True))
    assert app.db.read(old)["current"] and len(app.db.chats()) == 3
    next_start = Retention(app.db.path)
    assert next_start.status() == {"days": 30, "removed": 1, "failed": False}
    assert {c["id"] for c in app.db.chats()} == {new, pending}
    assert app.db.raster(new, 2, archive=True) == shared
    assert run(app, new, "重做")["current"]["version"] == 2
    assert run(app, pending, "红光第2层，近红外第1层")["current"]["version"] == 1
    assert len(app.db.lineage(new, 2)) == 2
    with closing(app.db.connect()) as db:
        assert db.execute("SELECT count(*) FROM inputs").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM source_hashes").fetchone()[0] == 2
    next_start.configure(RetentionChoice(days=None, confirmed=True))
    older(app.db.path, new, 40)
    assert Retention(app.db.path).status()["removed"] == 0


def test_K01_09_invalid_policy_or_different_project_stays_intact(tmp_path):
    a, b = [Project(tmp_path / f"{name}.smartapp") for name in ("一", "二")]
    key = b.create()
    older(b.path, key, 10)
    policy = Retention(a.path)
    policy.configure(RetentionChoice(days=1, confirmed=True))
    assert Retention(b.path).failed and b.read(key)["id"] == key
    policy.path.write_text("{}", encoding="utf-8")
    assert Retention(b.path).failed and b.read(key)["id"] == key
    assert execute("project.expire", {}, [], workspace=ProjectRef(b.path, key)).error == "denied"


def test_K01_09_opt_in_local_only(tmp_path):
    auth = {"authorization": "Bearer private-test", "origin": "http://testserver"}
    url = "/api/records/retention"
    with TestClient(create_app(tmp_path, "http://testserver", "private-test")) as client:
        assert client.get(url, headers=auth).json()["days"] is None
        assert client.post(url, headers=auth, json={"days": 1, "confirmed": False}).status_code == 409
        for bad in (True, 0, -1, 1.3, "16"):
            assert (
                client.post(url, headers=auth, json={"days": bad, "confirmed": True}).status_code == 422
            )
        assert not (tmp_path / "retention.json").exists()
        payload = {"days": 7, "confirmed": True}
        assert client.post(url, json=payload).status_code == 403
        assert client.post(url, headers=auth, json=payload).json()["days"] == 7
        assert json.loads((tmp_path / "retention.json").read_text())["days"] == 7
