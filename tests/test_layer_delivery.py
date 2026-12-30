"""Corrupted layer records must never be parsed as a fresh download request."""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_change import pair
from test_lineage import run
from test_ndvi import scene
from test_uncovered import dataset


@pytest.mark.parametrize("kind", ["ndvi", "change", "buffer"])
@pytest.mark.parametrize("fault", ["json", "duplicate", "other", "missing", "text", "bad-reference"])
def test_K18_03_K01_05_unreadable_reference_rejects_only_that_download(tmp_path, kind, fault):
    api = create_app(tmp_path, "http://testserver", "trial")
    service = api.state.service
    project = service.db
    key = project.create()
    command, files, route = {
        "ndvi": ("求NDVI", [scene()], "raster"),
        "change": ("比较两期影像，第1波段，阈值5", pair(), "raster?archive=true"),
        "buffer": ("半径10米缓冲区，导出未覆盖面", dataset(), "uncovered"),
    }[kind]
    value = run(service, key, command, files)["current"]
    assert value["analysis"] == kind
    other = project.create()
    run(service, other, "求NDVI", [scene(red=[[3, 5], [6, 9]])])
    table, field = ("vector_exports", "gpkgId") if kind == "buffer" else ("rasters", "rasterId")
    url = f"/api/chats/{key}/version/1/{route}"
    good = f"/api/chats/{other}/version/1/raster"
    with TestClient(
        api, headers={"authorization": "Bearer trial"}, raise_server_exceptions=False
    ) as client:
        assert client.get(url).status_code == 200
        backup = client.get(good).raise_for_status().content
        with closing(project.connect()) as db, db:
            record = db.execute("SELECT result FROM versions WHERE chat=?", (key,)).fetchone()[0]
            digest = value[field]
            if fault == "missing":
                db.execute(f"DELETE FROM {table} WHERE sha256=?", (digest,))
            elif fault == "text":
                db.execute(f"UPDATE {table} SET content=CAST(content AS TEXT) WHERE sha256=?", (digest,))
            else:
                altered = {
                    "json": '{"private":',
                    "duplicate": '{"' + field + '":"private",' + record[1:],
                    "other": record.replace(digest, "0" * 64),
                    "bad-reference": record.replace('"' + digest + '"', "{}"),
                }[fault]
                assert altered != record
                db.execute("UPDATE versions SET result=? WHERE chat=?", (altered, key))
        response = client.get(url)
        assert response.status_code == 409 and "private" not in response.text
        assert client.get(good).content == backup
        assert client.get(url.replace("/1/", "/2/")).status_code == 404
