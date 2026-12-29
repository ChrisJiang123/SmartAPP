"""Opening another chat must not silently normalize broken conversation history."""

import json
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from sa_spec.models import Issue
from sa_tools.project import ChatPosition
from test_lineage import run


@pytest.mark.parametrize(
    "fault",
    ["duplicate", "escaped", "nested", "invalid", "shape", "turn", "broken_result", "double_stat"],
)
def test_K01_05_K18_03_unreadable_chat_isolated(tmp_path, fault):
    api = create_app(tmp_path, "http://testserver", "unit")
    service = api.state.service
    project = service.db
    key = project.create()
    stable = run(service, key, "用示例数据试试")
    other = project.create()
    healthy = run(service, other, "用示例数据试试")["current"]
    with closing(project.connect()) as db, db:
        raw = db.execute("SELECT entries FROM chats WHERE id=?", (key,)).fetchone()[0]
        result = db.execute("SELECT result FROM versions WHERE chat=? AND num=1", (key,)).fetchone()[0]
        if fault in ("broken_result", "double_stat"):
            result = "{" if fault == "broken_result" else result.replace("{", '{"query":{},', 1)
            db.execute("UPDATE versions SET result=? WHERE chat=?", (result, key))
        else:
            raw = {
                "duplicate": raw.replace("{", '{"user":"临时标识",', 1),
                "escaped": raw.replace("{", r'{"us\u0065r":"临时标识",', 1),
                "nested": raw.replace("{", '{"data":{"a":1,"a":2},', 1),
                "invalid": "{",
                "shape": "{}",
                "turn": json.dumps([None]),
            }[fault]
            db.execute("UPDATE chats SET entries=? WHERE id=?", (raw, key))
    with TestClient(
        api, headers={"authorization": "Bearer unit", "origin": "http://testserver"}
    ) as client:
        path = "/api/chats/" + key
        for response in [
            client.get(path),
            client.post(path + "/say", json={"text": "改成800米", "files": []}),
            client.post(path + "/stop"),
        ]:
            assert response.status_code == 409 and response.json() == {}
        assert client.get("/api/chats/" + other).json()["current"] == healthy
        assert client.get("/api/chats").status_code == 200
    assert key not in service.jobs
    if fault not in ("broken_result", "double_stat"):
        with pytest.raises(Issue, match="integrity"):
            project.save(
                key, {"user": "继续", "answer": "新一轮"}, expected=ChatPosition.from_state(stable)
            )
    with closing(project.connect()) as db:
        assert db.execute("SELECT entries FROM chats WHERE id=?", (key,)).fetchone()[0] == raw
        assert (
            db.execute("SELECT result FROM versions WHERE chat=? AND num=1", (key,)).fetchone()[0]
            == result
        )
        assert db.execute("SELECT COUNT(*) FROM versions WHERE chat=?", (key,)).fetchone()[0] == 1
