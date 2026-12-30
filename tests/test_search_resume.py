"""A search must reopen the intended saved question even with duplicate labels."""

from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_zonal_preflight_chat import batch
from test_zonal_projection import REQUEST


def seed(path):
    app = Service(Project(path))
    keys = []
    for reply in ("地块的原始坐标系为 EPSG:4547", "宗地坐标系是 ＥＰＳＧ：４５４７"):
        key = app.db.create()
        assert run(app, key, REQUEST, batch())["pending"]
        assert run(app, key, reply)["current"]["version"] == 1
        keys.append(key)
    return keys


def test_K07_12_K11_04_same_label_search_and_continue_after_restart(tmp_path):
    path = tmp_path / "同名对话.smartapp"
    first, second = seed(path)
    app = Service(Project(path))
    db = app.db
    assert [c["label"] for c in db.chats()] == [REQUEST, REQUEST]
    initial = db.read(first)
    original = db.read(second)["current"]
    for query in ["ＥＰＳＧ：４５４７", "epsg:4547", "地块内变化面积为 200 平方米"]:
        assert [hit["id"] for hit in db.search_chats(query)["hits"]] == [second, first]
    (match,) = db.search_chats("宗地坐标系是")["hits"]
    assert match["id"] == second
    revised = run(app, match["id"], "阈值改为4")["current"]
    assert revised["version"] == 2 and revised["zonal"]["changed"] == 3
    assert db.read(first) == initial and db.read(second, 1)["current"] == original
    assert db.search_chats("地块内变化面积为 300 平方米")["hits"][0]["id"] == second
