"""Keep declarations scoped to a single preflight when replies interrupt the first turn."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import layer
from test_lineage import run
from test_service import ready
from test_web_vector_extent import EAST, web_pair


@pytest.mark.parametrize(("what", "action"), [("图层", "check"), ("地块", "parcel_check")])
def test_K18_03_K07_09_correct_source_and_target_while_inspecting(tmp_path, what, action):
    path = tmp_path / "检查中.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    words = [f"预检{what}，源 EPSG:3395", "改成源 EPSG:3857", "计算投影 EPSG:3395"]
    data = web_pair(EAST)[1:]
    original = data[0].model_dump()
    with app.lock:
        app.submit(k, words[0], data)
        for extra in words[1:]:
            app.submit(k, extra, [])
    state = ready(app, k)
    assert state["pending"] and not state["current"] and len(state["entries"]) == 1
    entry = state["entries"][0]
    assert entry["user"] == "\n".join(words)
    assert entry["checkedVector"] == {"action": action, "query": {"source": 3857, "epsg": 3395}}
    row = entry["inspection"][0]
    assert row["crs"] == 3857 and row["calculationCrs"] == 3395 and not row["issues"]
    assert data[0].model_dump() == original
    reopened = Service(Project(path))
    revised = run(reopened, k, "改用目标投影 EPSG:3857")
    assert revised["pending"] == state["pending"] and not revised["current"]
    result = revised["entries"][-1]["inspection"][0]
    assert result["calculationBounds"] == result["bounds"]


def test_K18_03_K07_09_new_attachment_stops_the_old_check(tmp_path):
    app = Service(Project(tmp_path / "再检查.smartapp"))
    k = app.db.create()
    files = [layer("车站", "Point", [[114, 30]], 4490)]
    with app.lock:
        app.submit(k, "检查地块，源 EPSG:3857", web_pair(EAST)[1:])
        app.submit(k, "计算投影 EPSG:3395", [])
        app.submit(k, "检查图层，源 EPSG:4490", files)
        app.submit(k, "目标投影 EPSG:4547", [])
    state = ready(app, k)
    assert state["pending"] and not state["current"] and len(state["entries"]) == 1
    entry = state["entries"][0]
    assert entry["interrupted"] == ["检查地块，源 EPSG:3857", "计算投影 EPSG:3395"]
    assert entry["files"] == [files[0].name]
    assert entry["checkedVector"] == {"action": "check", "query": {"source": 4490, "epsg": 4547}}
    assert entry["inspection"][0]["bounds"] == [114, 30, 114, 30]


@pytest.mark.parametrize("extra", ["EPSG:3395", "计算投影 EPSG:3395 或 3857"])
def test_K18_03_K07_09_no_guessing_on_interruption(tmp_path, extra):
    app = Service(Project(tmp_path / "纠错.smartapp"))
    k = app.db.create()
    with app.lock:
        app.submit(k, "检查图层，源 EPSG:3857", web_pair(EAST))
        app.submit(k, extra, [])
    state = ready(app, k)
    assert state["pending"] and not state["current"]
    entry = state["entries"][-1]
    assert "inspection" not in entry and "checkedVector" not in entry
