"""Review the selected history snapshot and never overlay an unverified parent."""

import sqlite3

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_change import pair
from test_lineage import run


@pytest.fixture
def history_client(tmp_path):
    api = create_app(tmp_path, "http://testserver", "preview")
    service = api.state.service
    key = service.db.create()
    run(service, key, "比较两期影像，第1波段，阈值5", pair())
    run(service, key, "阈值改成4")
    with TestClient(api, headers={"authorization": "Bearer preview"}) as client:
        yield service.db, key, client, f"/api/chats/{key}/version/"


@pytest.mark.parametrize("field", ["result", "file", "duplicate", "source"])
def test_K01_05_K18_03_history_preview_uses_checked_rows(history_client, field):
    db, key, client, base = history_client
    assert client.get(base + "2").json()["before"]["version"] == 1
    with sqlite3.connect(db.path) as c:
        if field == "result":
            c.execute(
                "UPDATE versions SET result=json_set(result,'$.metrics[1][1]','private-value') WHERE num=2"
            )
        elif field == "file":
            digest = db.read(key)["current"]["rasterId"]
            c.execute("UPDATE rasters SET content=x'0103' WHERE sha256=?", (digest,))
        elif field == "duplicate":
            c.execute("""UPDATE versions SET result='{"count":9,'||substr(result,2) WHERE num=2""")
        else:
            c.execute("UPDATE inputs SET files='[]'")
    response = client.get(base + "2")
    assert response.status_code == 409
    assert "private-value" not in response.text and "current" not in response.text
    if field != "source":
        assert client.get(base + "1").json()["current"]["version"] == 1
    assert db.read(key)["current"]["version"] == 2


@pytest.mark.parametrize("bad", ["record", "file", "missing"])
def test_K01_05_K09_01_keep_viewable_version_without_invalid_comparison(history_client, bad):
    db, key, client, base = history_client
    with sqlite3.connect(db.path) as c:
        if bad == "missing":
            c.execute("DELETE FROM versions WHERE num=1")
        elif bad == "record":
            c.execute("UPDATE versions SET result='{}' WHERE num=1")
        else:
            digest = db.read(key, 1)["current"]["rasterId"]
            c.execute("UPDATE rasters SET content=x'0104' WHERE sha256=?", (digest,))
    result = client.get(base + "2").raise_for_status().json()
    assert result["current"]["version"] == 2
    assert result["before"] is None and "对比" in result["warning"]
    assert len(result["entries"]) == 2


@pytest.mark.parametrize("n", [0, -1, 3, 2**63, 10**70])
def test_K01_05_unavailable_version_has_no_preview(history_client, n):
    _, _, client, base = history_client
    assert client.get(base + str(n)).status_code == 404
