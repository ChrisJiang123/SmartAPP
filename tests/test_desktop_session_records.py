"""Two real services can see new commits without sharing a read snapshot."""

from sa_tools.open_project import open_existing
from test_desktop_project import desktop, turn


def test_K01_01_K01_05_K03_04_no_pinned_snapshot_or_stale_review(tmp_path):
    home = tmp_path / "主窗口"
    project = home / "本机" / "SmartApp.smartapp"
    with desktop(home) as owner:
        key = owner.post("/api/chats").raise_for_status().json()["id"]
        uri = "/api/chats/" + key
        first = turn(owner, key, "用示例数据试试")
        with desktop(tmp_path / "第二个窗口", project=project) as other:
            assert other.get(uri).raise_for_status().json()["current"] == first
            ticket = owner.post("/api/records/review").raise_for_status().json()["ticket"]
            second = turn(other, key, "改成 500 米")
            assert second["version"] == 2 and second["parent"] == 1
            assert owner.post("/api/records/clear", json={"ticket": ticket}).status_code == 409
            assert owner.get(uri).raise_for_status().json()["current"] == second
            assert turn(owner, key, "撤销") == first
            assert turn(other, key, "重做") == second
            latest = owner.post("/api/records/review").raise_for_status().json()["ticket"]
            cleared = owner.post("/api/records/clear", json={"ticket": latest}).raise_for_status().json()
            assert cleared == {"cleared": 1, "checkpointPending": False}
            assert other.get("/api/chats").raise_for_status().json() == []
        assert (project / "project.db-wal").is_file()
        assert owner.get("/api/chats").raise_for_status().json() == []
    assert not (project / "project.db-wal").exists()
    assert open_existing(project).chats() == []
