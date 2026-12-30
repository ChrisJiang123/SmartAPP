"""The live view must not trust a version that history and downloads already reject."""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_lineage import run


@pytest.fixture
def live(tmp_path):
    app = create_app(tmp_path, "http://testserver", "live")
    service = app.state.service
    key = service.db.create()
    first = run(service, key, "用示例数据试试")["current"]
    second = run(service, key, "改成800米")["current"]
    assert second["parent"] == first["version"] == 1
    with TestClient(
        app, headers={"authorization": "Bearer live", "origin": "http://testserver"}
    ) as client:
        yield service, key, client, f"/api/chats/{key}", second


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE versions SET result=json_remove(result,'$.crs') WHERE num=2",
        "UPDATE versions SET parent=num WHERE num=2",
        "UPDATE versions SET parent=NULL WHERE num=2",
        "UPDATE chats SET head=99",
        "UPDATE chats SET head=-1",
        "UPDATE chats SET head=NULL",
        "DELETE FROM versions WHERE num=2",
    ],
)
def test_K01_05_K18_03_live_read_and_followup_require_a_valid_head(live, sql):
    service, key, client, url, second = live
    assert client.get(url).json()["current"] == second
    with closing(service.db.connect()) as db, db:
        db.execute(sql)
        saved = tuple(db.execute("SELECT head,entries FROM chats").fetchone())
    for method in ("get", "say", "stop"):
        response = (
            client.get(url)
            if method == "get"
            else client.post(
                url + "/" + method, json={"text": "改成500米", "files": []} if method == "say" else {}
            )
        )
        assert response.status_code == 409 and response.json() == {}
    assert key not in service.jobs
    assert client.get(url + "/version/1").json()["current"]["version"] == 1
    assert client.get(url + "/version/99").status_code == 404
    with closing(service.db.connect()) as db:
        assert tuple(db.execute("SELECT head,entries FROM chats").fetchone()) == saved


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM versions WHERE num=1",
        "UPDATE versions SET result=json_set(result,'$.query.radius',2) WHERE num=1",
        "UPDATE versions SET result='{}' WHERE num=1",
    ],
)
def test_K01_05_K09_01_live_comparison_omits_a_broken_parent(live, sql):
    service, _, client, url, second = live
    assert client.get(url).json()["before"]["version"] == 1
    with closing(service.db.connect()) as db, db:
        db.execute(sql)
    state = client.get(url).raise_for_status().json()
    assert state["current"] == second and state["before"] is None and "对比" in state["viewWarning"]


def test_K01_04_K01_05_live_legacy_and_blank_chat_remain_readable(live):
    service, _, client, url, second = live
    with closing(service.db.connect()) as db, db:
        db.execute("UPDATE chats SET entries=json_remove(entries,'$[0].resultStamp','$[1].resultStamp')")
    assert client.get(url).json()["current"] == second
    empty = service.db.create()
    assert client.get("/api/chats/" + empty).json()["current"] is None


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE versions SET result=json_set(result,'$.query.radius',37) WHERE num=2",
        "UPDATE versions SET result=json_set(result,'$.rows[0].area',-1) WHERE num=2",
        "UPDATE versions SET dataset='other' WHERE num=2",
    ],
)
def test_K01_05_K03_04_K18_03_hidden_faulty_result_can_only_be_undone(live, sql):
    service, _, client, url, _ = live
    with closing(service.db.connect()) as db, db:
        db.execute(sql)
        record = tuple(db.execute("SELECT * FROM versions WHERE num=2").fetchone())
    response = client.get(url).raise_for_status().json()
    assert response["current"] == {"version": 2, "parent": 1, "unavailable": True}
    assert response["before"] is None and "撤销" in response["viewWarning"]
    assert "warning" not in response
    assert client.get(url + "/version/2").status_code == 409
    rejected = run_live(client, url, "把半径改成500米")
    assert rejected["current"] == response["current"] and "核对备份" in rejected["entries"][-1]["answer"]
    valid = run_live(client, url, "撤销刚才的修改")
    assert valid["current"]["version"] == 1 and "viewWarning" not in valid
    assert run_live(client, url, "重做")["current"] == valid["current"]
    with closing(service.db.connect()) as db:
        assert tuple(db.execute("SELECT * FROM versions WHERE num=2").fetchone()) == record
        assert db.execute("SELECT COUNT(*) FROM versions").fetchone()[0] == 2


def run_live(client, url, text):
    import time

    state = client.post(url + "/say", json={"text": text, "files": []}).raise_for_status().json()
    until = time.monotonic() + 5
    while state["busy"] and time.monotonic() < until:
        time.sleep(0.01)
        state = client.get(url).raise_for_status().json()
    assert not state["busy"]
    return state


def test_K18_03_live_ignore_reserved_keys_but_reject_export(live):
    service, _, client, url, second = live
    with closing(service.db.connect()) as db, db:
        db.execute(
            "UPDATE versions SET result=json_set(result,'$.parent',0,'$.version',38,'$.dataset','other') WHERE num=2"
        )
    state = client.get(url).json()
    assert state["current"] == second and "核对" in state["viewWarning"]
    assert client.get(url + "/version/2").status_code == 409
    assert run_live(client, url, "撤销")["current"]["version"] == 1
