"""Verify each historical change image with its own table before download."""

from contextlib import closing
from io import BytesIO
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_live_version import run_live


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.stats.stable',90000)",
        "json_set(result,'$.validity.rows[0].pixels',8)",
        "json_set(result,'$.rates.changedPercent',37.5)",
        "json_set(result,'$.stats.increase',3,'$.stats.decrease',0)",
        "json_set(json_remove(result,'$.validity'),'$.stats.beforeInvalid',2,'$.stats.afterInvalid',0)",
    ],
)
def test_K01_05_K02_02_K11_03_K18_03_download_and_undo_early_change(tmp_path, edit):
    root = tmp_path / "SmartApp.smartapp"
    service = Service(Project(root))
    key = service.db.create()
    first = run(service, key, "比较两期影像，第1波段，阈值5", pair())["current"]
    second = run(service, key, "阈值改成4")["current"]
    assert first["stats"]["area"] == 200 and second["stats"]["area"] == 300
    original = service.db.raster(key, 1, archive=True)
    with ZipFile(BytesIO(original)) as bundle:
        assert bundle.testzip() is None and b"stable,3,300" in bundle.read("pixels.csv")

    def snapshot(db):
        return [
            row[0] for row in db.execute("SELECT result FROM versions WHERE chat=? ORDER BY num", (key,))
        ], [row[0] for row in db.execute("SELECT files FROM inputs ORDER BY id")]

    with closing(service.db.connect()) as db, db:
        db.execute(
            "UPDATE chats SET entries=json_remove(entries,'$[0].resultStamp','$[1].resultStamp') WHERE id=?",
            (key,),
        )
        db.execute("UPDATE versions SET result=" + edit + " WHERE chat=? AND num=2", (key,))
        saved = snapshot(db)
    url = f"/api/chats/{key}"
    api = create_app(tmp_path, "http://testserver", "local-test")
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}
    with TestClient(api, headers=headers) as client:
        state = client.get(url).raise_for_status().json()
        assert state["current"]["unavailable"] and "撤销" in state["viewWarning"]
        assert client.get(url + "/version/2").status_code == 409
        assert client.get(url + "/version/2/raster?archive=true").status_code == 409
        assert client.get(url + "/version/1/raster?archive=true").raise_for_status().content == original
        assert run_live(client, url, "撤销")["current"] == first
        assert run_live(client, url, "重做")["current"] == first

    restored = Service(Project(root))
    assert restored.state(key, strict_result=True)["current"] == first
    assert restored.db.raster(key, 1, archive=True) == original
    with closing(restored.db.connect()) as db:
        assert snapshot(db) == saved
