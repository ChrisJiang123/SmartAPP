"""A malformed saved scalar must not become a different value on the desktop."""

import json
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from sa_tools.project import ProjectRef, saved_result, saved_turns
from sa_tools.registry import execute
from test_lineage import run


@pytest.mark.parametrize("field", ["result", "entries"])
@pytest.mark.parametrize(
    "bad",
    ["NaN", "Infinity", "-Infinity", "2.5e+310", "-1e309", r'"\ud800"', r'"\uDC00"', r'{"\ud8a1":1}'],
)
def test_K01_05_K18_03_bad_scalar_cannot_be_reopened_or_silently_serialized(tmp_path, field, bad):
    api = create_app(tmp_path, "http://testserver", "test")
    service = api.state.service
    key = service.db.create()
    run(service, key, "用示例数据试试")
    other = service.db.create()
    with closing(service.db.connect()) as db, db:
        table = "versions" if field == "result" else "chats"
        owner = "chat" if field == "result" else "id"
        clause = f"{table} WHERE {owner}=?"
        raw = db.execute(f"SELECT {field} FROM {clause}", (key,)).fetchone()[0]
        changed = raw.replace("{", '{"private":' + bad + ",", 1)
        db.execute(f"UPDATE {table} SET {field}=? WHERE {owner}=?", (changed, key))
    with TestClient(
        api,
        headers={"authorization": "Bearer test", "origin": "http://testserver"},
        raise_server_exceptions=False,
    ) as client:
        url = "/api/chats/" + key
        for response in [
            client.get(url),
            client.get(url + "/version/1"),
            client.post(url + "/say", json={"text": "改成600米", "files": []}),
        ]:
            assert response.status_code == 409 and response.json() == {}
        assert client.get("/api/chats/" + other).status_code == 200
    ref = ProjectRef(service.db.path, key)
    for name in ("project.audit", "project.lineage"):
        assert execute(name, {}, [], workspace=ref).error == "integrity"
    with closing(service.db.connect()) as db:
        assert db.execute(f"SELECT {field} FROM {clause}", (key,)).fetchone()[0] == changed
        assert db.execute("SELECT COUNT(*) FROM versions").fetchone()[0] == 1


@pytest.mark.parametrize("ascii_only", [True, False])
def test_K01_04_K18_03_valid_unicode_and_ordinary_numeric_extremes_survive(ascii_only):
    doc = {"📍测点": r"原样的 \uD800", "count": 0, "limits": [1.7976931348623157e308, 5e-324, -0.0]}
    assert saved_result(json.dumps(doc, ensure_ascii=ascii_only)) == doc
    assert saved_turns(json.dumps([doc], ensure_ascii=ascii_only)) == [doc]
