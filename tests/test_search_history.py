"""Locating old text never changes the active map, the next edit or its undo."""

from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_search_resume import seed

LONG_NOTE = "外业资料📍" + "西侧待核对，" * 210 + "深处的测点Ａ１０" + "，东侧待核对" * 50


def test_K07_12_K11_04_keep_original_long_message_after_restart(tmp_path):
    path = tmp_path / "排版.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, LONG_NOTE)
    assert state["entries"][0]["user"] == LONG_NOTE
    db = Project(path)
    (hit,) = db.search_chats("测点a10", locate=True)["hits"]
    assert hit["part"] == "user" and hit["turn"] == 1 and hit["id"] == key
    start, end = hit["offsets"]
    assert LONG_NOTE[start:end] == "测点Ａ１０" and "测点Ａ１０" in hit["snippet"]
    assert db.read(key)["entries"] == state["entries"]


def test_K07_12_K07_15_K11_04_reading_old_answers_never_restores_their_version(tmp_path):
    path = tmp_path / "保持版本.smartapp"
    first, key = seed(path)
    app = Service(Project(path))
    other = app.db.read(first)
    original = app.db.read(key)["current"]
    for version in range(2, 9):
        result = run(app, key, "阈值改为10" if version % 2 else "阈值改为4")
        assert result["current"]["version"] == version
    current = app.db.read(key)
    app = Service(Project(path))
    hit = app.db.search_chats("地块内变化面积为 200 平方米", locate=True)["hits"][0]
    assert hit["id"] == key and hit["turn"] == 2 and hit["part"] == "answer"
    assert app.db.read(key) == current
    assert run(app, key, "阈值改为10")["current"]["version"] == 9
    assert run(app, key, "撤销")["current"] == current["current"]
    assert app.db.read(key, 1)["current"] == original and app.db.read(first) == other
