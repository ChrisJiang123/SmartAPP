"""Reject ambiguous retention, expiry and clear instructions without touching a project."""

import json

import pytest
from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from sa_tools.retention import Retention, RetentionChoice
from test_lineage import run
from test_retention import older


@pytest.mark.parametrize("duplicate", ['"days":null,', '"d\\u0061ys":90,', '"device":0,', '"inode":0,'])
def test_K01_09_ambiguous_local_policy_never_expires(tmp_path, duplicate):
    app = Service(Project(tmp_path / "保留.smartapp"))
    key = app.db.create()
    run(app, key, "用示例数据试试")
    older(app.db.path, key, 4)
    settings = Retention(app.db.path)
    settings.configure(RetentionChoice(days=1, confirmed=True))
    saved = settings.path.read_text("utf8")
    settings.path.write_text("{" + duplicate + saved[1:], encoding="utf8")
    assert Retention(app.db.path).status() == {"days": None, "failed": True, "removed": 0}
    assert app.db.read(key)["current"]["version"] == 1


@pytest.mark.parametrize("days", [True, False, 1.5, "1", 0, -1])
def test_K03_02_K01_09_invalid_policy_cannot_enter_expiry(tmp_path, days):
    app = Service(Project(tmp_path / "保留.smartapp"))
    key = app.db.create()
    run(app, key, "用示例数据试试")
    older(app.db.path, key, 45)
    result = execute(
        "project.expire", {}, [], workspace=ProjectRef(app.db.path, key, retention_days=days)
    )
    assert result.error == "denied" and app.db.chats()[0]["id"] == key


def test_K01_09_ambiguous_json_rejected_before_any_deletion(tmp_path):
    auth = {
        "authorization": "Bearer private-test",
        "origin": "http://testserver",
        "content-type": "application/json",
    }
    app = create_app(tmp_path, "http://testserver", "private-test")
    with TestClient(app, headers=auth) as c:
        key = app.state.service.db.create()
        run(app.state.service, key, "用示例数据试试")
        for body in (
            '{"confirmed":false,"confirmed":true,"days":1}',
            '{"days":null,"confirmed":true,"d\\u0061ys":1}',
        ):
            assert c.post("/api/records/retention", content=body).status_code == 422
        assert c.get("/api/records/retention").json()["days"] is None
        assert not (tmp_path / "retention.json").exists()
        ticket = c.post("/api/records/review").json()["ticket"]
        bad = '{"ticket":"invalid","ti\\u0063ket":' + json.dumps(ticket) + "}"
        assert c.post("/api/records/clear", content=bad).status_code == 422
        assert app.state.service.db.read(key)["current"]["version"] == 1
        accepted = c.post("/api/records/clear", json={"ticket": ticket})
        assert accepted.status_code == 200 and accepted.json()["cleared"] == 1
