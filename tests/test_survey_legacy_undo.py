"""A malformed table must not prevent returning to the previous survey."""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_lineage import run
from test_live_version import run_live
from test_survey_legacy_columns import old_survey


@pytest.mark.parametrize("spatial", [False, True])
def test_K01_05_K07_06_K11_03_K18_03_undo_keeps_earlier_columns(tmp_path, spatial):
    app, key, first = old_survey(tmp_path / "SmartApp.smartapp", spatial)
    next_map = run(app, key, "把标题改成第二次复核")["current"]
    assert next_map["version"] == 2
    with closing(app.db.connect()) as db, db:
        db.execute("UPDATE chats SET entries=json_remove(entries,'$[1].resultStamp') WHERE id=?", (key,))
        change = (
            "json_remove(result,'$.rows[4].spacePosition')"
            if spatial
            else "json_set(result,'$.rows[4].spatial',0)"
        )
        db.execute("UPDATE versions SET result=" + change + " WHERE chat=? AND num=2", (key,))
        bad = db.execute("SELECT result FROM versions WHERE num=2").fetchone()[0]
    api = create_app(tmp_path, "http://testserver", "local-test")
    url = f"/api/chats/{key}"
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}
    with TestClient(api, headers=headers) as client:
        live = client.get(url).raise_for_status().json()
        assert live["current"]["unavailable"] and "撤销" in live["viewWarning"]
        assert client.get(url + "/version/2").status_code == 409
        recovered = run_live(client, url, "撤销")
        assert recovered["current"] == first and "viewWarning" not in recovered
        assert run_live(client, url, "重做")["current"] == first
    with closing(app.db.connect()) as db:
        assert db.execute("SELECT result FROM versions WHERE num=2").fetchone()[0] == bad
