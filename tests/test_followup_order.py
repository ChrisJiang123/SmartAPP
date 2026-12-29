"""A rapid correction may arrive just after its own preceding calculation finished."""

import pytest
from test_visible_turns import connect, finished


def send(api, url, text, seen, after=None):
    return (
        api.post(url + "/say", json={"text": text, "seen": seen, "after": after})
        .raise_for_status()
        .json()
    )


def test_K03_04_K18_03_one_immediate_correction_after_own_save(tmp_path):
    with connect(tmp_path) as api:
        url = "/api/chats/" + api.post("/api/chats").json()["id"]
        send(api, url, "用示例数据试试", 0)
        finished(api, url)
        first = send(api, url, "改成 500 米", 1)
        ready = finished(api, url)
        assert len(ready["entries"]) == 2
        assert "receipt" not in ready and first["receipt"] not in str(ready)
        next_turn = send(api, url, "等等，只算东边那片", 1, first["receipt"])
        assert "warning" not in next_turn
        state = finished(api, url)
        assert state["current"]["query"]["side"] == "east"
        assert state["current"]["query"]["radius"] == 500
        replay = send(api, url, "撤销", 2, first["receipt"])
        assert "warning" in replay and replay["current"] == state["current"]


@pytest.mark.parametrize(
    "case", ["other-window", "other-chat", "another-turn", "unknown", "new-process"]
)
def test_K03_04_K18_03_unrelated_update_cannot_be_consumed(tmp_path, case):
    with connect(tmp_path) as a, connect(tmp_path) as b:
        url = "/api/chats/" + a.post("/api/chats").json()["id"]
        receipt = send(a, url, "用示例数据试试", 0)["receipt"]
        ready = finished(a, url)
        seen = 0
        if case == "other-chat":
            other = "/api/chats/" + a.post("/api/chats").json()["id"]
            receipt = send(a, other, "用示例数据试试", 0)["receipt"]
            finished(a, other)
        if case in ("another-turn", "other-window"):
            active = b if case == "other-window" else a
            send(active, url, "改成800米", 1)
            ready = finished(active, url)
            assert len(ready["entries"]) == 2
            seen = 1
        if case == "unknown":
            receipt = "a" * 32
        stale = send(b if case == "new-process" else a, url, "撤销", seen, receipt)
        assert "warning" in stale and stale["entries"] == ready["entries"]
        assert stale["current"] == ready["current"] and not stale["busy"]
