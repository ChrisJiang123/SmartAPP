"""A usable GeoPackage does not make a contradictory saved table usable."""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import Project
from test_lineage import run
from test_live_version import run_live
from test_uncovered import dataset, inspect


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.rows[0].remaining',123456789)",
        "json_set(result,'$.parcels[0].hit',json('false'))",
        "json_set(result,'$.count',0)",
    ],
)
def test_K01_05_K02_02_K11_03_K18_03_legacy_buffer_recovery(tmp_path, edit):
    root = tmp_path / "SmartApp.smartapp"
    service = Service(Project(root))
    key = service.db.create()
    run(service, key, "半径10米缓冲区", dataset())
    first = run(service, key, "导出未覆盖面")["current"]
    last = run(service, key, "半径改成25米")["current"]
    assert first["remaining"] == 8000 and last["remaining"] == 5000
    first_file = service.db.uncovered(key, 2)
    assert inspect(first_file)[0][2] == 8000

    def versions(db):
        return [
            row[0] for row in db.execute("SELECT result FROM versions WHERE chat=? ORDER BY num", (key,))
        ]

    with closing(service.db.connect()) as db, db:
        db.execute(
            "UPDATE chats SET entries=json_remove(entries,'$[1].resultStamp','$[2].resultStamp') WHERE id=?",
            (key,),
        )
        db.execute("UPDATE versions SET result=" + edit + " WHERE chat=? AND num=3", (key,))
        saved = versions(db)
    url = f"/api/chats/{key}"
    api = create_app(tmp_path, "http://testserver", "local-test")
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}
    with TestClient(api, headers=headers) as client:
        state = client.get(url).raise_for_status().json()
        assert state["current"]["unavailable"] and "撤销" in state["viewWarning"]
        assert client.get(url + "/version/3").status_code == 409
        assert client.get(url + "/version/3/uncovered").status_code == 409
        assert client.get(url + "/version/2/uncovered").raise_for_status().content == first_file
        assert run_live(client, url, "撤销")["current"] == first
        assert run_live(client, url, "重做")["current"] == first
        answer = run_live(client, url, "地块0的未覆盖面积是多少平方米")["entries"][-1]
        assert answer["parcelLookup"]["row"]["remaining"] == 8000
        assert "8000" in answer["answer"] and "123456789" not in answer["answer"]

    reopened = Service(Project(root)).state(key, strict_result=True)
    assert reopened["current"] == first and reopened["entries"][-1] == answer
    with closing(service.db.connect()) as db:
        assert versions(db) == saved
