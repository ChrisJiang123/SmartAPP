"""Hide interrupted projected edges without damaging the recorded conversation."""

from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import Project
from test_lineage import run
from test_live_version import run_live
from test_pacific_review import saved
from test_pacific_seams import crossing


def test_K01_05_K07_06_K18_03_stale_surface_is_not_a_public_map(tmp_path):
    app, key, first, second = saved(tmp_path / "SmartApp.smartapp")
    api = create_app(tmp_path, "http://testserver", "local-test")
    url = f"/api/chats/{key}"
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}
    with TestClient(api, headers=headers) as client:
        for suffix, version, parent in [("", 2, 1), ("/version/1", 1, 0), ("/version/2", 2, 1)]:
            state = client.get(url + suffix).raise_for_status().json()
            assert state["current"] == {"version": version, "parent": parent, "unavailable": True}
            assert state["before"] is None
            warning = state["viewWarning"]
            assert f"第 {version} 版" in warning and "180°" in warning and "重算" in warning
        report = run_live(client, url, "核对本次对话")
        assert report["entries"][-1]["audit"]["pacificReview"] == [1, 2]
        assert report["current"]["unavailable"] and not report["before"]
        assert run_live(client, url, "撤销")["current"]["version"] == 1
        assert run_live(client, url, "重做")["current"]["version"] == 2
    assert app.db.read(key)["current"] == second
    assert app.db.read(key, 1)["current"] == first


def test_K07_06_K11_03_restore_valid_result_and_hide_old_comparison(tmp_path):
    app, key, _, _ = saved(tmp_path)
    current = run(app, key, "源 EPSG:3832，计算投影 EPSG:3832，学校周边做500米缓冲区", crossing())[
        "current"
    ]
    fresh = Service(Project(tmp_path))
    live = fresh.state(key, strict_result=True)
    assert current["version"] == 3 and live["current"] == current
    assert live["before"] is None
    assert "viewWarning" not in live
    assert fresh.db.read(key, 3, review=True)["current"] == current
    old = fresh.db.read(key, 1, review=True)
    assert "180°" in old["viewWarning"] and old["current"]["unavailable"]
    assert fresh.state(key, strict_result=True)["current"] == current
