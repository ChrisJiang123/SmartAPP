import threading
import time

from fastapi.testclient import TestClient
from sa_agent import work
from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import Project
from sa_tools.registry import sample_files

ORIGIN = "http://127.0.0.1:4567"


def test_K11_03_local_only(tmp_path):
    app = create_app(tmp_path, ORIGIN, "secret")
    client = TestClient(app, base_url=ORIGIN)
    assert client.get("/api/chats").status_code == 403
    client.headers.update({"Authorization": "Bearer secret"})
    assert client.post("/api/chats").status_code == 403
    client.headers.update({"Origin": "http://example.invalid"})
    assert client.get("/api/chats").status_code == 403
    client.headers.update({"Origin": ORIGIN})
    assert client.get("/api/chats", headers={"Host": "other"}).status_code == 403
    assert client.get("/api/chats").json() == []
    assert not client.post("/api/chats").json()["entries"]


def ready(app, key):
    for _ in range(500):
        state = app.state(key)
        if not state["busy"]:
            return state
        time.sleep(0.01)
    raise AssertionError("timeout")


def test_K17_05_gis_reopen(tmp_path):
    db = tmp_path / "中文 项目.smartapp"
    service = Service(Project(db))
    key = service.db.create()
    service.submit(key, "离水源 500 米以内的地块有哪些", sample_files())
    a = ready(service, key)["current"]
    service.submit(key, "改成 800 米", [])
    b = ready(service, key)["current"]
    assert b["version"] == 2 and b["count"] > a["count"] and b["mu"] > a["mu"]
    service = Service(Project(db))
    service.submit(key, "把刚才那张图的标题改成水源保护区", [])
    c = ready(service, key)["current"]
    assert c["version"] == 3 and c["query"]["title"] == "水源保护区" and c["rows"] == b["rows"]
    service.submit(key, "退回去", [])
    assert ready(service, key)["current"] == b
    service.submit(key, "改成 -800 米", [])
    assert ready(service, key)["current"] == b


def test_K17_07_steer_and_stop(tmp_path, monkeypatch):
    event = threading.Event()
    go = threading.Event()
    real = work.execute

    def blocked(*args):
        event.set()
        assert go.wait(5)
        return real(*args)

    monkeypatch.setattr(work, "execute", blocked)
    service = Service(Project(tmp_path / "a.smartapp"))
    key = service.db.create()
    service.submit(key, "用示例数据试试", [])
    assert event.wait(2)
    service.submit(key, "改成 800 米", [])
    service.submit(key, "等等，只算东边那片", [])
    go.set()
    result = ready(service, key)["current"]
    assert (
        result["version"] == 1 and result["query"]["side"] == "east" and result["query"]["radius"] == 800
    )
    go.clear()
    event.clear()
    service.submit(key, "改成1公里", [])
    assert event.wait(2)
    service.stop(key)
    go.set()
    assert ready(service, key)["current"] == result


def test_K17_07_steering_after_computation_and_before_commit(tmp_path, monkeypatch):
    # Pause only the first job after the actual spatial command has returned.
    # Check both sides of the commit boundary without depending on processor speed.
    computed, release = threading.Event(), threading.Event()
    threads = []
    execute = work.execute

    def pause_first(*args, **kwargs):
        result = execute(*args, **kwargs)
        if args[0] == "gis.near" and not threads:
            threads.append(threading.current_thread())
            computed.set()
            assert release.wait(10)
        return result

    monkeypatch.setattr(work, "execute", pause_first)
    db = tmp_path / "中途修改.smartapp"
    service = Service(Project(db))
    key = service.db.create()
    service.submit(key, "离水源 500 米以内的地块有哪些", sample_files())
    try:
        assert computed.wait(5)
        assert service.state(key)["busy"]
        service.submit(key, "等等，只算东边那片", [])
        corrected = ready(service, key)
        assert len(corrected["entries"]) == 1
        assert corrected["current"]["version"] == 1
        assert corrected["current"]["query"]["side"] == "east"
    finally:
        release.set()
    threads[0].join(5)
    assert not threads[0].is_alive()
    service = Service(Project(db))
    assert ready(service, key) == corrected
    service.submit(key, "改为800米", [])
    after = ready(service, key)
    assert len(after["entries"]) == 2 and after["current"]["version"] == 2


def test_missing_distance_keeps_inputs(tmp_path):
    service = Service(Project(tmp_path / "p.smartapp"))
    key = service.db.create()
    service.submit(key, "查一下水源附近的地块", sample_files())
    state = ready(service, key)
    assert state["entries"][-1]["options"] and state["pending"]
    service.submit(key, "你定", [])
    assert ready(service, key)["current"]["query"]["radius"] == 500
