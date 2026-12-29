"""A fresh upload supersedes an in-flight job, without transferring its options."""

from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_ndvi import scene
from test_service import ready

FIRST = "比较两期影像，第1波段，阈值5"


def replace(app, k):
    with app.lock:
        app.submit(k, FIRST, pair())
        app.submit(k, "阈值改成6", [])
        app.submit(k, "计算NDVI", [scene()])
    return ready(app, k)


def test_K18_03_K01_05_K07_09_interrupted_text_is_not_part_of_new_file_request(tmp_path):
    path = tmp_path / "换文件.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    state = replace(app, k)
    assert state["current"]["analysis"] == "ndvi" and state["current"]["version"] == 1
    assert len(state["entries"]) == 1
    entry = state["entries"][-1]
    assert entry["user"] == "计算NDVI" and entry["files"] == [scene().name]
    assert entry["interrupted"] == [FIRST, "阈值改成6"]
    assert Service(Project(path)).state(k) == state
    assert run(app, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 1


def test_K18_03_K01_05_K07_09_new_images_cannot_borrow_an_earlier_band(tmp_path):
    app = Service(Project(tmp_path / "原文件.smartapp"))
    k = app.db.create()
    images = pair()
    images[0].name = "另一期.tif"
    with app.lock:
        app.submit(k, FIRST, pair())
        app.submit(k, "阈值改成6", images)
    state = ready(app, k)
    assert not state["current"] and state["pending"]
    entry = state["entries"][-1]
    assert entry["user"] == "阈值改成6" and entry["interrupted"] == [FIRST]
    assert "另一期.tif" in entry["files"]
    result = run(app, k, FIRST)["current"]
    assert result["version"] == 1 and result["origins"]["band"]["turn"] == 2
    assert "另一期.tif" in "".join(result["notices"])


def test_K18_03_K07_09_only_the_new_batch_accepts_further_corrections(tmp_path):
    app = Service(Project(tmp_path / "换两次.smartapp"))
    k = app.db.create()
    with app.lock:
        app.submit(k, "没写明白", pair())
        app.submit(k, "计算NDVI", [scene()])
        app.submit(k, FIRST, pair())
        app.submit(k, "阈值改为6", [])
    state = ready(app, k)
    assert state["current"]["stats"]["area"] == 0
    entry = state["entries"][-1]
    assert entry["interrupted"] == ["没写明白", "计算NDVI"]
    assert entry["user"] == FIRST + "\n阈值改为6"
    assert state["current"]["origins"]["threshold"]["quote"] == "阈值改为6"
