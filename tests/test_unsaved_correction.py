"""A correction must not run against the previous map after its request was lost."""

from test_project_commit import install_fault, restore
from test_visible_turns import connect, finished


def test_K03_04_K18_03_queued_correction_stops_if_its_base_rolled_back(tmp_path):
    with connect(tmp_path) as api:
        url = "/api/chats/" + api.post("/api/chats").json()["id"]
        project = api.app.state.service.db
        api.post(url + "/say", json={"text": "用示例数据试试", "seen": 0}).raise_for_status()
        original = finished(api, url)
        install_fault(project, "BEFORE UPDATE ON chats", "SELECT RAISE(IGNORE)")
        update = {"text": "改成800米", "seen": 1}
        accepted = api.post(url + "/say", json=update).raise_for_status().json()
        failed = finished(api, url)
        restore(project)
        next_edit = {"text": "只算东边那片", "seen": 1, "after": accepted["receipt"]}
        correction = api.post(url + "/say", json=next_edit).raise_for_status().json()
        assert correction == failed
        assert finished(api, url)["current"] == original["current"]
        api.post(url + "/say", json=update).raise_for_status()
        manual = finished(api, url)
        assert manual["current"]["query"]["radius"] == 800
        assert "warning" not in manual and len(manual["entries"]) == 2
