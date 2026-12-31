"""An optional first progress read can wake early without repeating the request."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient
from sa_agent import work
from sa_server.api import create_app
from test_open_project import AUTH, URL
from test_service import ready


def paused(tmp_path, monkeypatch):
    app = create_app(tmp_path, URL, "test")
    service = app.state.service
    key = service.db.create()
    started, release = Event(), Event()
    execute = work.execute

    def blocked(*args, **kwargs):
        started.set()
        assert release.wait(10)
        return execute(*args, **kwargs)

    monkeypatch.setattr(work, "execute", blocked)
    receipt = service.submit(key, "用示例数据试试", [], seen=0)
    assert receipt and started.wait(4)
    return app, service, key, release


@pytest.mark.parametrize("ending", ["done", "stop", "replace"])
def test_K07_09_K07_13_K17_07_retired_job_wakes_its_reader(tmp_path, monkeypatch, ending):
    _, service, key, release = paused(tmp_path, monkeypatch)
    try:
        pending = service.jobs[key]
        entered = Event()
        gate = pending.finished
        original = gate.wait

        def observe(timeout=None):
            # Do not race the scheduler for 32 ms. Check the actual budget and
            # keep the instrumented waiter parked until the operation releases it.
            assert timeout == 0.032
            entered.set()
            assert original(5)
            return True

        monkeypatch.setattr(gate, "wait", observe)
        with ThreadPoolExecutor(max_workers=1) as pool:
            reader = pool.submit(service.wait_for_turn, key)
            assert entered.wait(3)
            other = service.db.create()
            assert not service.state(other)["busy"]
            service.wait_for_turn(other)
            if ending == "stop":
                service.stop(key)
            elif ending == "replace":
                service.submit(key, "改成800米", [])
            else:
                release.set()
            assert reader.result(timeout=3) is None
            assert gate.is_set()
            if ending == "replace":
                assert service.state(key)["busy"]["words"] == ["用示例数据试试", "改成800米"]
    finally:
        release.set()
        state = ready(service, key)
    assert len(state["entries"]) == 1
    if ending == "stop":
        assert state["current"] is None
    else:
        assert state["current"]["version"] == 1
        assert state["current"]["count"] == (116 if ending == "replace" else 73)


def test_K07_13_K11_03_only_opted_in_authorized_first_read_waits(tmp_path, monkeypatch):
    app, service, key, release = paused(tmp_path, monkeypatch)
    try:
        path = "/api/chats/" + key
        called = []
        monkeypatch.setattr(service.jobs[key].finished, "wait", lambda timeout: called.append(timeout))
        with TestClient(app, base_url=URL) as client:
            wait = {"X-SmartApp-Wait": "turn"}
            assert client.get(path, headers=wait).status_code == 403
            client.headers.update(AUTH)
            assert client.get(path).json()["busy"]
            assert client.get(path, headers={"X-SmartApp-Wait": "1h"}).json()["busy"]
            assert not called
            busy = client.get(path, headers=wait)
            assert called == [0.032]
            assert busy.json()["busy"]["words"] == ["用示例数据试试"]
            assert busy.headers["cache-control"] == "no-store"
            release.set()
            ready(service, key)
            after = client.get(path, headers=wait).json()
            assert after["current"]["version"] == 1 and not after["busy"] and len(after["entries"]) == 1
            assert called == [0.032]
    finally:
        release.set()
        ready(service, key)
