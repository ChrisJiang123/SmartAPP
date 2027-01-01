"""Old metre tables stay usable after a later map contradicts its CRS."""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import Project
from test_lineage import run
from test_live_version import run_live
from test_projection_legacy_values import earlier_projection


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.unit','degree')",
        "json_set(result,'$.query.meridian',117)",
        "json_set(result,'$.query.prefix',json('false'))",
    ],
)
def test_K01_05_K02_02_K07_06_K11_03_undo_reopen_and_look_up_metres(tmp_path, edit):
    folder = tmp_path / "SmartApp.smartapp"
    app, key, _ = earlier_projection(folder, "json_remove(result,'$.unit','$.query.width')")
    initial = app.state(key, strict_result=True)["current"]
    changed = run(app, key, "加带号")["current"]
    assert changed["version"] == 2 and changed["rows"][0]["east"] == 38500000

    def stored(db):
        return [
            row[0] for row in db.execute("SELECT result FROM versions WHERE chat=? ORDER BY num", (key,))
        ]

    with closing(app.db.connect()) as db, db:
        db.execute("UPDATE chats SET entries=json_remove(entries,'$[1].resultStamp') WHERE id=?", (key,))
        db.execute("UPDATE versions SET result=" + edit + " WHERE chat=? AND num=2", (key,))
        originals = stored(db)
    url = f"/api/chats/{key}"
    api = create_app(tmp_path, "http://testserver", "local-test")
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}
    with TestClient(api, headers=headers) as client:
        invalid = client.get(url).raise_for_status().json()
        assert invalid["current"]["unavailable"] and "撤销" in invalid["viewWarning"]
        assert client.get(url + "/version/2").status_code == 409
        assert client.get(url + "/version/1").raise_for_status().json()["current"] == initial
        assert run_live(client, url, "撤销")["current"] == initial
        assert run_live(client, url, "重做")["current"] == initial
        state = run_live(client, url, "测点A10的东坐标是多少米")
        entry = state["entries"][-1]
        assert state["current"] == initial and entry["pointLookup"]["coordinate"]["value"] == 500000
        assert entry["pointLookup"]["unit"] == "m" and "500000.0 米" in entry["answer"]
    reopened = Service(Project(folder)).state(key, strict_result=True)
    assert reopened["current"] == initial and reopened["entries"][-1] == entry
    with closing(app.db.connect()) as db:
        assert stored(db) == originals
