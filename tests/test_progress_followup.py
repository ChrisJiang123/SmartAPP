"""One optional follow-up read can return saved work during the usual polling interval."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient
from test_open_project import AUTH, URL
from test_service import ready
from test_wait_for_turn import paused

FOLLOWUP = {"X-SmartApp-Wait": "progress"}


def test_K07_13_K11_03_followup_is_bounded_and_opt_in(tmp_path, monkeypatch):
    app, service, key, release = paused(tmp_path, monkeypatch)
    path = "/api/chats/" + key
    calls = []
    monkeypatch.setattr(service.jobs[key].finished, "wait", lambda timeout: calls.append(timeout))
    try:
        with TestClient(app, base_url=URL) as client:
            assert client.get(path, headers=FOLLOWUP).status_code == 403
            client.headers.update(AUTH)
            for headers in ({}, {"X-SmartApp-Wait": "130"}, {"X-SmartApp-Wait": "progress,turn"}):
                assert client.get(path, headers=headers).json()["busy"]
            assert not calls
            first = client.get(path, headers={"X-SmartApp-Wait": "turn"})
            second = client.get(path, headers=FOLLOWUP)
            assert calls == [0.032, 0.130]
            assert first.json() == second.json()
            assert second.headers["cache-control"] == "no-store"
            release.set()
            ready(service, key)
            assert client.get(path, headers=FOLLOWUP).json() == client.get(path).json()
            assert calls == [0.032, 0.130]
    finally:
        release.set()
        ready(service, key)


@pytest.mark.parametrize("ending", ["save", "stop", "replace"])
def test_K07_09_K07_13_K17_07_retiring_turn_releases_followup(tmp_path, monkeypatch, ending):
    app, service, key, release = paused(tmp_path, monkeypatch)
    path = "/api/chats/" + key
    waiting = Event()
    original = service.jobs[key].finished.wait

    def observe(timeout=None):
        assert timeout == 0.130
        waiting.set()
        return original(5)

    monkeypatch.setattr(service.jobs[key].finished, "wait", observe)
    with (
        TestClient(app, base_url=URL, headers=AUTH) as client,
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        try:
            reader = pool.submit(client.get, path, headers=FOLLOWUP)
            assert waiting.wait(3)
            other = service.db.create()
            assert not client.get("/api/chats/" + other, headers=FOLLOWUP).json()["busy"]
            if ending == "save":
                release.set()
            elif ending == "replace":
                service.submit(key, "改成800米", [])
            else:
                service.stop(key)
            reply = reader.result(timeout=3).raise_for_status().json()
            if ending == "replace":
                assert reply["busy"]["words"] == ["用示例数据试试", "改成800米"]
            elif ending == "save":
                assert reply["current"]["count"] == 73 and not reply["busy"]
            else:
                assert reply["current"] is None and not reply["busy"]
        finally:
            release.set()
            state = ready(service, key)
    assert len(state["entries"]) == 1
    if ending == "replace":
        assert state["current"]["count"] == 116
