"""A correct archive checksum cannot override a broken unit declaration."""

import hashlib
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_buffer_archive import read_split
from test_legacy_buffer_areas import earlier
from test_lineage import run
from test_live_version import run_live
from test_uncovered import dataset


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.displayFactor',1)",
        "json_set(result,'$.displayUnit','公顷')",
        "json_set(result,'$.displayArea',15)",
        "json_set(result,'$.mu',15)",
    ],
)
def test_K01_05_K03_04_K18_03_download_original_with_verified_unit(tmp_path, edit):
    def make_api():
        return create_app(tmp_path, "http://testserver", "local-test")

    service = make_api().state.service
    key = service.db.create()
    first = run(service, key, "半径10米缓冲区，面积按亩显示", dataset())["current"]
    assert first["covered"] == 2000 and first["displayArea"] == 3
    change = run(service, key, "把缓冲区的半径改到 25 米，并导出成果包")
    second = change["current"]
    assert second["covered"] == 5000 and second["displayArea"] == 7.5
    digest = change["entries"][-1]["bufferBundle"]["sha256"]
    original = run(service, key, "下载第1版的缓冲区成果包")
    prior = original["entries"][-1]["bufferBundle"]["sha256"]
    earlier(service, key)
    earlier(service, key, edit, number=2)
    uri = "/api/chats/" + key
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}

    def versions():
        with closing(service.db.connect()) as db:
            return db.execute("SELECT result FROM versions WHERE chat=? ORDER BY num", (key,)).fetchall()

    before = versions()
    with TestClient(make_api(), headers=headers) as client:
        assert client.get(uri + "/version/2").status_code == 409
        denied = client.get(uri + "/version/2/buffer", params={"sha256": digest})
        assert denied.status_code == 409
        allowed = client.get(uri + "/version/1/buffer", params={"sha256": prior})
        assert hashlib.sha256(allowed.raise_for_status().content).hexdigest() == prior
        read_split(allowed.content, False)
        assert run_live(client, uri, "撤销")["current"] == first
        assert run_live(client, uri, "重做")["current"] == first
    assert make_api().state.service.state(key, strict_result=True)["current"] == first
    assert versions() == before
