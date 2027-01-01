"""An unusable old survey must neither replace nor block the verified version."""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_lineage import run
from test_live_version import run_live
from test_peak_lookup import lookup
from test_survey_legacy_columns import old_survey


@pytest.mark.parametrize(
    "spatial,edit",
    [
        (False, "json_remove(result,'$.rows[4].deltaE')"),
        (False, "json_set(result,'$.rows[5].id','004')"),
        (False, "json_set(result,'$.rows[4].outsideM',-1)"),
        (True, "json_set(result,'$.stats.maxCheckSpatial',42)"),
    ],
)
def test_K01_05_K07_06_K11_03_K18_03_recover_readings_without_rewriting_history(tmp_path, spatial, edit):
    app, key, first = old_survey(tmp_path / "SmartApp.smartapp", spatial)
    assert run(app, key, "把标题改成二次测量")["current"]["version"] == 2
    query = "SELECT result FROM versions WHERE chat=? AND num=2"
    with closing(app.db.connect()) as db, db:
        db.execute("UPDATE chats SET entries=json_remove(entries,'$[1].resultStamp') WHERE id=?", (key,))
        db.execute("UPDATE versions SET result=" + edit + " WHERE chat=? AND num=2", (key,))
        original = db.execute(query, (key,)).fetchone()[0]

    row = first["rows"][4]
    label = row["id"]
    api = create_app(tmp_path, "http://testserver", "local-test")
    url = f"/api/chats/{key}"
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}
    with TestClient(api, headers=headers) as client:
        current = client.get(url).raise_for_status().json()
        assert current["current"]["unavailable"] and "撤销" in current["viewWarning"]
        assert client.get(url + "/version/2").status_code == 409
        assert client.get(url + "/version/1").raise_for_status().json()["current"] == first
        assert run_live(client, url, "撤销")["current"] == first
        assert run_live(client, url, "重做")["current"] == first
        ok = run_live(client, url, f"测点{label}的东残差是多少米")
        assert ok["current"] == first
        assert ok["entries"][-1]["pointLookup"]["residual"] == {
            "field": "deltaE",
            "role": "check",
            "value": row["deltaE"],
        }
        assert lookup(app, key, version=2, point_id=label, residual="deltaE").error == "integrity"
    with closing(app.db.connect()) as db:
        assert db.execute(query, (key,)).fetchone()[0] == original
