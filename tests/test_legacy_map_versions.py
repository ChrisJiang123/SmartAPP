"""Contradictions between a preserved map and its table block only the affected version."""

import pytest
from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import Project
from test_legacy_buffer_areas import earlier
from test_legacy_buffer_restore import test_K01_05_K02_02_K11_03_K18_03_legacy_buffer_recovery as restore
from test_lineage import run
from test_live_version import run_live
from test_parcel_lookup import mapped


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.rows[0].distance',1)",
        "json_set(result,'$.rows[0].area',10001,'$.rows[0].remaining',5001,'$.area',10001,'$.remaining',5001)",
        "json_set(result,'$.query.side','west')",
    ],
)
def test_K01_05_K03_04_K18_03_copy_before_bad_projected_layer(tmp_path, edit):
    # A line through the centre is at distance zero. The square has area
    # 10,000 and its centre is included on the east side of the divider.
    restore(tmp_path, edit)


def test_K01_05_K03_04_K18_03_return_to_original_map_without_the_wrong_distance(tmp_path):
    root = tmp_path / "SmartApp.smartapp"
    service, key, first = mapped(root)
    latest = run(service, key, "改成800米")["current"]
    assert latest["count"] == 2 and latest["rows"][1]["distance"] == 700
    earlier(service, key)
    earlier(service, key, "json_set(result,'$.rows[1].distance',699)", number=2)
    uri = "/api/chats/" + key
    api = create_app(tmp_path, "http://testserver", "local-test")
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}
    with TestClient(api, headers=headers) as client:
        assert client.get(uri + "/version/2").status_code == 409
        assert run_live(client, uri, "撤销")["current"] == first
        assert run_live(client, uri, "重做")["current"] == first
        entry = run_live(client, uri, "地块0在哪")["entries"][-1]
        assert entry["parcelLookup"]["row"]["distance"] == 500
        assert "500" in entry["answer"] and "699" not in entry["answer"]
    restored = Service(Project(root)).state(key, strict_result=True)
    assert restored["current"] == first and restored["entries"][-1] == entry
