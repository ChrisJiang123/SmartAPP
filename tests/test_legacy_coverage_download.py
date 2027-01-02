"""A misplaced map overlay cannot accompany an otherwise intact saved GeoPackage."""

import hashlib
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_coverage_export import covered
from test_legacy_buffer_areas import earlier
from test_lineage import run
from test_live_version import run_live
from test_parcel_lookup import BUFFER, mapped


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.parcels[0].coverage',json_extract(result,'$.parcels[2].geometry'))",
        "json_set(result,'$.coverageCount',9999)",
        "json_set(result,'$.uncoveredCount',2)",
    ],
)
def test_K01_05_K03_04_K18_03_only_download_the_consistent_coverage_version(tmp_path, edit):
    service, key, _ = mapped(tmp_path / "SmartApp.smartapp", BUFFER)
    first = run(service, key, "导出覆盖面")["current"]
    later = run(service, key, "改成810米")["current"]
    assert first["coverageCount"] == later["coverageCount"] == 2
    earlier(service, key, number=2)
    earlier(service, key, edit, number=3)

    def versions():
        with closing(service.db.connect()) as db:
            return db.execute("SELECT result FROM versions WHERE chat=? ORDER BY num", (key,)).fetchall()

    records = versions()
    url = f"/api/chats/{key}"
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}
    api = create_app(tmp_path, "http://testserver", "local-test")
    with TestClient(api, headers=headers) as client:
        assert client.get(url + "/version/3").status_code == 409
        assert client.get(url + "/version/3/coverage").status_code == 409
        original = client.get(url + "/version/2/coverage").raise_for_status().content
        assert hashlib.sha256(original).hexdigest() == first["gpkgId"]
        assert [row[0] for row in covered(original)] == ["0", "1"]
        assert run_live(client, url, "撤销")["current"] == first
        assert run_live(client, url, "重做")["current"] == first
        answer = run_live(client, url, "地块0的覆盖面积是多少平方米")["entries"][-1]
        assert answer["parcelLookup"]["row"]["covered"] == 10000
        assert answer["parcelLookup"]["version"] == 2 and "10000" in answer["answer"]
    assert service.state(key, strict_result=True)["current"] == first
    assert versions() == records
