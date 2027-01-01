"""A failed save must wake the following progress read with the correct operation."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_tools.project import Project
from test_open_project import AUTH, URL
from test_progress_followup import FOLLOWUP
from test_project_commit import install_fault, restore
from test_service import ready
from test_visible_turns import finished
from test_wait_for_turn import paused


def test_K07_09_K07_13_K17_07_followup_failure_then_reopen(tmp_path, monkeypatch):
    app, service, key, release = paused(tmp_path, monkeypatch)
    path = "/api/chats/" + key
    job = service.jobs[key]
    assert job.receipt
    with (
        TestClient(app, base_url=URL, headers=AUTH) as client,
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        first = client.get(path, headers={"X-SmartApp-Wait": "turn"}).raise_for_status()
        assert first.json()["busy"] and first.headers["X-SmartApp-Wait"] == "progress"
        waiting = Event()
        original = job.finished.wait

        def held(timeout=None):
            assert timeout == 0.130
            waiting.set()
            return original(5)

        monkeypatch.setattr(job.finished, "wait", held)
        install_fault(service.db, "BEFORE UPDATE ON chats", "SELECT RAISE(IGNORE)")
        try:
            pending = pool.submit(client.get, path, headers=FOLLOWUP)
            assert waiting.wait(3)
            release.set()
            response = pending.result(timeout=5).raise_for_status()
            state = response.json()
            assert "X-SmartApp-Wait" not in response.headers
            assert state["unsavedReceipt"] == job.receipt and "未保存" in state["warning"]
            assert not state["busy"] and state["current"] is None and not state["entries"]
            assert client.get(path).json() == state == client.get(path, headers=FOLLOWUP).json()
        finally:
            release.set()
            ready(service, key)
            restore(service.db)

        accepted = client.post(path + "/say", json={"text": "用示例数据试试", "seen": 0})
        assert accepted.raise_for_status().json()["receipt"] != job.receipt
        saved = finished(client, path)
        assert len(saved["entries"]) == 1 and saved["current"]["count"] == 73
        assert saved["current"]["version"] == 1 and "warning" not in saved
    reopened = Service(Project(service.db.path.parent)).state(key, strict_result=True)
    assert reopened["current"] == saved["current"] and reopened["entries"] == saved["entries"]
