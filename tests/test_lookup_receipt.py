"""A saved measurement answer must stay attached to its own question and positions."""

import json
from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_parcel_lookup import mapped
from test_project_points import project_points


def alter(app, key, mutate):
    with closing(app.db.connect()) as db, db:
        values = json.loads(db.execute("SELECT entries FROM chats WHERE id=?", (key,)).fetchone()[0])
        mutate(values[-1])
        changed = json.dumps(values)
        db.execute("UPDATE chats SET entries=? WHERE id=?", (changed, key))
    return changed


@pytest.mark.parametrize(
    "problem", ["position", "question", "answer", "removed", "count", "lost", "invalid"]
)
def test_K03_02_K07_06_K18_03_changed_answer_cannot_move_distance_marker(tmp_path, problem):
    folder = tmp_path / "最近位置.smartapp"
    app, key, first = mapped(folder)
    second = run(app, key, "改成800米")["current"]
    assert run(app, key, "撤销")["current"] == first
    clean = run(app, key, "地块0离水源多远")["entries"][-1]
    assert clean["parcelLookup"]["segment"]["reference"]["east"] == 500000

    def edit(entry):
        if problem == "position":
            entry["parcelLookup"]["segment"]["reference"]["east"] += 2000
        elif problem == "question":
            entry["user"] = "地块1离水源多远"
        elif problem == "answer":
            entry["answer"] = "替换的距离"
        elif problem == "count":
            entry["parcelLookup"]["segment"]["ties"] = True
        elif problem == "invalid":
            entry["lookupStamp"] = []
        elif problem == "removed":
            del entry["parcelLookup"]
        else:
            del entry["lookupStamp"]

    changed = alter(app, key, edit)
    reopened = Service(Project(folder))
    for state in [reopened.state(key, strict_result=True), reopened.db.read(key, 1, review=True)]:
        assert state["current"] == first
        latest = state["entries"][-1]
        assert "parcelLookup" not in latest and "重新询问" in latest["answer"]
        assert "500" not in latest["answer"]
    with closing(reopened.db.connect()) as db:
        assert db.execute("SELECT entries FROM chats WHERE id=?", (key,)).fetchone()[0] == changed
    review = run(reopened, key, "核对本次对话")
    assert "audit" not in review["entries"][-1] and "重新询问" in review["entries"][-1]["answer"]
    again = run(reopened, key, "地块0离水源多远")
    assert again["entries"][-1]["parcelLookup"] == clean["parcelLookup"]
    assert run(reopened, key, "重做")["current"] == second


@pytest.mark.parametrize("kind", ["pointLookup", "parcelLookup"])
def test_K03_02_K07_06_prior_projects_still_open_and_new_positions_are_checked(tmp_path, kind):
    folder = tmp_path / "旧定位.smartapp"
    if kind == "pointLookup":
        app, key, first = project_points(folder)
        question = "定位测点A10"
    else:
        app, key, first = mapped(folder)
        question = "定位地块0"
    clean = run(app, key, question)["entries"][-1]
    assert "segment" not in clean[kind]
    alter(app, key, lambda entry: entry.pop("lookupStamp"))
    reopened = Service(Project(folder))
    state = reopened.state(key, strict_result=True)
    assert state["current"] == first
    assert state["entries"][-1][kind] == clean[kind]
    assert "audit" in run(reopened, key, "核对本次对话")["entries"][-1]
    refreshed = run(reopened, key, question)["entries"][-1]
    assert refreshed[kind] == clean[kind]

    def edit(entry):
        if kind == "pointLookup":
            entry[kind]["point"]["east"] += 2000
        else:
            entry[kind]["version"] += 1

    alter(reopened, key, edit)
    state = Service(Project(folder)).state(key, strict_result=True)
    assert state["current"] == first and state["entries"][-3][kind] == clean[kind]
    assert kind not in state["entries"][-1]
    assert "重新询问" in state["entries"][-1]["answer"]


def test_K03_06_K07_06_receipts_stay_in_storage(tmp_path):
    app, key, _ = mapped(tmp_path / "同一块地.smartapp")
    values = []
    for question in ("标出地块0", "定位地块0", "定位地块 0"):
        run(app, key, question)
        for view in (
            app.db.read(key),
            app.db.read(key, 1, review=True),
            app.state(key, strict_result=True),
        ):
            last = view["entries"][-1]
            assert "parcelLookup" in last and "lookupStamp" not in last
            values.append({k: v for k, v in last.items() if k != "user"})
    assert all(item == values[0] for item in values)
    with closing(app.db.connect()) as db:
        saved = json.loads(db.execute("SELECT entries FROM chats WHERE id=?", (key,)).fetchone()[0])
        assert len({item["lookupStamp"] for item in saved[-3:]}) == 3


@pytest.mark.parametrize("locate", [False, True])
def test_K03_02_K07_06_K18_03_search_never_repeats_a_hidden_measurement(tmp_path, locate):
    app, key, _ = mapped(tmp_path / "对话查找.smartapp")
    run(app, key, "地块0的距离是多少")
    known = run(app, key, "地块0离水源多远")["entries"][-1]
    assert "水源" in known["answer"]
    altered = alter(app, key, lambda entry: entry.update(answer="错误值 17654 米"))
    assert not app.db.search_chats("17654", locate=locate)["hits"]
    for word, part, turn in [
        ("重新询问", "answer", 3),
        ("地块0离水源", "user", 3),
        ("最近距离", "answer", 2),
    ]:
        found = app.db.search_chats(word, locate=locate)["hits"]
        assert len(found) == 1
        item = found[0]
        assert item["id"] == key and item["part"] == part and item["turn"] == turn
        visible = app.state(key, strict_result=True)["entries"][turn - 1][part]
        assert word in item["snippet"] and "错误值" not in item["snippet"]
        if locate:
            assert visible[slice(*item["offsets"])] == word
    with closing(app.db.connect()) as db:
        assert db.execute("SELECT entries FROM chats WHERE id=?", (key,)).fetchone()[0] == altered
