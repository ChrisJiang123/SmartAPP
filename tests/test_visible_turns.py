"""Send the visible chat position so a stale window cannot issue an undo."""

import time

from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_service import ORIGIN


def connect(path):
    return TestClient(
        create_app(path, ORIGIN, "temporary"),
        base_url=ORIGIN,
        headers={"Authorization": "Bearer temporary", "Origin": ORIGIN},
    )


def finished(api, url):
    for _ in range(500):
        state = api.get(url).raise_for_status().json()
        if not state["busy"]:
            return state
        time.sleep(0.01)
    raise AssertionError("timeout")


def test_K03_04_K18_03_check_seen_turns_before_submitting(tmp_path):
    with connect(tmp_path) as left, connect(tmp_path) as right:
        url = "/api/chats/" + left.post("/api/chats").json()["id"]

        def send(api, text, seen):
            response = api.post(url + "/say", json={"text": text, "seen": seen})
            response.raise_for_status()
            return finished(api, url)

        a = send(left, "用示例数据试试", 0)
        assert a["current"]["version"] == 1
        b = send(right, "改成800米", 1)
        assert b["current"]["version"] == 2
        rejected = send(left, "撤销", 1)
        assert not rejected["busy"] and "未保存" in rejected["warning"]
        assert rejected["current"] == b["current"] and rejected["entries"] == b["entries"]
        assert "warning" not in right.get(url).json()
        new = send(left, "撤销", 2)
        assert new["current"] == a["current"] and "warning" not in new
        for invalid in (False, -1, 1.0, "3"):
            assert left.post(url + "/say", json={"text": "重做", "seen": invalid}).status_code == 422
        assert len(right.get(url).json()["entries"]) == 3
        # Older offline tools can still send a turn without a visible conversation.
        assert right.post(url + "/say", json={"text": "重做"}).status_code == 200
        assert finished(right, url)["current"] == b["current"]


def test_K03_04_K18_03_new_message_without_result_also_advances_position(tmp_path):
    with connect(tmp_path) as api:
        url = "/api/chats/" + api.post("/api/chats").json()["id"]
        api.post(url + "/say", json={"text": "查看版本树"}).raise_for_status()
        current = finished(api, url)
        assert not current["current"] and len(current["entries"]) == 1
        answer = (
            api.post(url + "/say", json={"text": "用示例数据试试", "seen": 0}).raise_for_status().json()
        )
        assert "warning" in answer and not answer["busy"] and answer["entries"] == current["entries"]
