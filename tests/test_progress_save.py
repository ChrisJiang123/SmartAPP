"""A read that wakes on a failed commit still sees its own warning and receipt."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi.testclient import TestClient
from test_open_project import AUTH, URL
from test_project_commit import install_fault, restore
from test_visible_turns import finished
from test_wait_for_turn import paused


def test_K07_09_K07_13_K17_07_K01_04_signal_on_rollback_without_replaying(tmp_path, monkeypatch):
    app, service, key, release = paused(tmp_path, monkeypatch)
    path = "/api/chats/" + key
    current = service.jobs[key]
    receipt = current.receipt
    assert receipt
    waiting = Event()
    original = current.finished.wait

    def observe(timeout=None):
        assert timeout == 0.032
        waiting.set()
        assert original(5)
        return True

    monkeypatch.setattr(current.finished, "wait", observe)
    install_fault(service.db, "BEFORE UPDATE ON chats", "SELECT RAISE(IGNORE)")
    with (
        TestClient(app, base_url=URL, headers=AUTH) as client,
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        try:
            read = pool.submit(client.get, path, headers={"X-SmartApp-Wait": "turn"})
            assert waiting.wait(3)
            release.set()
            response = read.result(timeout=6).raise_for_status().json()
            assert response["unsavedReceipt"] == receipt and "未保存" in response["warning"]
            assert not response["entries"] and not response["busy"] and response["current"] is None
            assert client.get(path).json() == response
        finally:
            release.set()
            restore(service.db)
        accepted = (
            client.post(path + "/say", json={"text": "用示例数据试试", "seen": 0})
            .raise_for_status()
            .json()
        )
        assert accepted["receipt"] != receipt
        saved = finished(client, path)
        assert len(saved["entries"]) == 1 and saved["current"]["count"] == 73
        assert "warning" not in saved
