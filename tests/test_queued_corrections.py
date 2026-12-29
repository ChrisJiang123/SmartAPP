"""Corrections queued by one editor may cross successive completed saves."""

import pytest
from test_followup_order import send
from test_visible_turns import connect, finished


@pytest.mark.parametrize("initial", [0, 1])
def test_K03_04_K18_03_chained_updates_return_authoritative_position(tmp_path, initial):
    with connect(tmp_path) as api:
        url = "/api/chats/" + api.post("/api/chats").json()["id"]
        words = ["用示例数据试试", "改成 500 米", "只算东边那片", "把标题改成东岸"]
        if initial:
            send(api, url, words[0], 0)
            finished(api, url)
        position, token = initial, None
        receipts = set()
        for index, sentence in enumerate(words[initial:], initial):
            result = send(api, url, sentence, position, token)
            assert "warning" not in result
            position, token = result["acceptedAt"], result["receipt"]
            assert position == index
            assert token and token not in receipts
            receipts.add(token)
            state = finished(api, url)
            assert len(state["entries"]) == index + 1
            assert "acceptedAt" not in state and "receipt" not in state
        current = state["current"]
        assert current["query"]["radius"] == 500 and current["query"]["side"] == "east"
        assert "东岸" in str(current) and current["version"] == 4


def test_K03_04_K18_03_receipt_cannot_skip_another_window(tmp_path):
    with connect(tmp_path) as first, connect(tmp_path) as other:
        url = "/api/chats/" + first.post("/api/chats").json()["id"]
        a = send(first, url, "用示例数据试试", 0)
        finished(first, url)
        b = send(first, url, "改成 500 米", 0, a["receipt"])
        finished(first, url)
        send(other, url, "改成 800 米", 2)
        saved = finished(other, url)
        refused = send(first, url, "只算东边那片", b["acceptedAt"], b["receipt"])
        assert "warning" in refused and refused["entries"] == saved["entries"]
        assert "acceptedAt" not in refused and "receipt" not in refused
        assert refused["current"] == saved["current"]


def test_K03_04_K18_03_older_tools_get_no_receipt(tmp_path):
    with connect(tmp_path) as api:
        url = "/api/chats/" + api.post("/api/chats").json()["id"]
        state = send(api, url, "用示例数据试试", None)
        assert "acceptedAt" not in state and "receipt" not in state
        assert finished(api, url)["current"]["version"] == 1
