"""Only a successful first read of a running job advertises a follow-up."""

from fastapi.testclient import TestClient
from test_open_project import AUTH, URL
from test_service import ready
from test_wait_for_turn import paused


def test_K07_13_K11_03_offer_is_specific_to_first_live_read(tmp_path, monkeypatch):
    app, service, key, release = paused(tmp_path, monkeypatch)
    path = "/api/chats/" + key
    header = "X-SmartApp-Wait"
    try:
        with TestClient(app, base_url=URL, headers=AUTH) as client:
            for request in ({}, {header: "turn"}, {header: "progress"}, {header: "unknown"}):
                response = client.get(path, headers=request).raise_for_status()
                assert response.json()["busy"]
                if request.get(header) == "turn":
                    assert response.headers[header] == "progress"
                else:
                    assert header not in response.headers
                assert response.headers["cache-control"] == "no-store"
            release.set()
            ready(service, key)
            done = client.get(path, headers={header: "turn"}).raise_for_status()
            assert done.json()["current"]["count"] == 73 and header not in done.headers
    finally:
        release.set()
        ready(service, key)
