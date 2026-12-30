"""An accepted request can still fail between background work and commit."""

import pytest
from sa_spec import zh
from test_project_commit import install_fault, restore, snapshot
from test_visible_turns import connect, finished


@pytest.mark.parametrize(
    "event,body,reason",
    [
        ("BEFORE UPDATE ON chats", "SELECT RAISE(IGNORE)", "核对"),
        ("AFTER UPDATE ON chats", "UPDATE redo SET num=99 WHERE chat=NEW.id", "核对"),
        ("BEFORE UPDATE ON chats", "SELECT RAISE(ABORT,'private details')", "写入"),
    ],
)
def test_K01_04_K03_04_K18_03_rollback_warns_the_originating_window(tmp_path, event, body, reason):
    with connect(tmp_path) as api, connect(tmp_path) as other:
        url = "/api/chats/" + api.post("/api/chats").json()["id"]
        project = api.app.state.service.db
        for seen, text in enumerate(["用示例数据试试", "改成100米", "撤销"]):
            api.post(url + "/say", json={"text": text, "seen": seen}).raise_for_status()
            state = finished(api, url)
        assert state["current"]["version"] == 1
        prior = snapshot(project)
        install_fault(project, event, body)
        request = {"text": "查看来源", "seen": 3}
        accepted = api.post(url + "/say", json=request).raise_for_status().json()
        rejected = finished(api, url)
        assert reason in rejected["warning"] and "未保存" in rejected["warning"]
        assert "其他窗口" not in rejected["warning"]
        assert "private details" not in str(rejected)
        assert rejected["unsavedReceipt"] == accepted["receipt"]
        assert rejected["entries"] == state["entries"]
        assert rejected["current"] == state["current"]
        assert snapshot(project) == prior
        assert finished(api, url) == rejected
        assert "warning" not in finished(other, url)
        restore(project)
        response = api.post(url + "/say", json={"text": "重做", "seen": 3}).raise_for_status().json()
        assert response["receipt"] != accepted["receipt"]
        done = finished(api, url)
        assert done["current"]["version"] == 2
        assert "warning" not in done and "unsavedReceipt" not in done


def test_K03_04_K18_03_stale_send_is_not_a_disk_failure(tmp_path):
    with connect(tmp_path) as api:
        url = "/api/chats/" + api.post("/api/chats").json()["id"]
        edit = {"text": "用示例数据试试", "seen": 0}
        api.post(url + "/say", json=edit).raise_for_status()
        assert len(finished(api, url)["entries"]) == 1
        stale = api.post(url + "/say", json=edit).raise_for_status().json()
        assert stale["warning"] == zh.ERRORS["chat_changed"]
        assert "receipt" not in stale and "unsavedReceipt" not in stale
