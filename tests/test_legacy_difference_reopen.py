"""Reopen an earlier difference-based export without rewriting a single saved number."""

from contextlib import closing

from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_legacy_difference import curve
from test_live_version import run_live


def test_K01_05_K03_04_K18_03_reopen_and_query_exported_difference(tmp_path):
    service, key, first, exported = curve(tmp_path / "SmartApp.smartapp")
    payload = service.db.uncovered(key, 2)
    row = exported["rows"][1]
    assert row["id"] == "1" and row["remaining"] != first["rows"][1]["remaining"]
    url = f"/api/chats/{key}"
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}

    def versions():
        with closing(service.db.connect()) as db:
            return db.execute("SELECT result FROM versions WHERE chat=? ORDER BY num", (key,)).fetchall()

    original = versions()
    api = create_app(tmp_path, "http://testserver", "local-test")
    with TestClient(api, headers=headers) as client:
        assert client.get(url).raise_for_status().json()["current"] == exported
        assert client.get(url + "/version/2/uncovered").raise_for_status().content == payload
        assert run_live(client, url, "撤销")["current"] == first
        assert run_live(client, url, "重做")["current"] == exported
        entry = run_live(client, url, "地块1的未覆盖面积是多少平方米")["entries"][-1]
        assert entry["parcelLookup"]["row"] == row
        assert str(row["remaining"]) in entry["answer"]
    reopened = create_app(tmp_path, "http://testserver", "local-test").state.service
    assert reopened.state(key, strict_result=True)["entries"][-1] == entry
    assert reopened.db.uncovered(key, 2) == payload
    assert versions() == original
