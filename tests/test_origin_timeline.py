"""A version must not borrow a quotation from the future or change its basis on rename."""

import json
import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project, ProjectRef
from test_change import pair
from test_lineage import run
from test_origins import ASK
from test_project_audit import check


def update(svc, key, n, alter):
    with sqlite3.connect(svc.db.path) as db:
        row = db.execute("SELECT result FROM versions WHERE chat=? AND num=?", (key, n)).fetchone()
        data = json.loads(row[0])
        alter(data)
        db.execute("UPDATE versions SET result=? WHERE chat=? AND num=?", (json.dumps(data), key, n))


def reject(svc, key, n):
    assert check(svc, key).error == "integrity"
    with pytest.raises(Issue, match="integrity"):
        svc.db.lineage(key, n)
    with pytest.raises(Issue, match="integrity"):
        ProjectRef(svc.db.path, key).checked_version(n)


@pytest.mark.parametrize("kind", ["band", "threshold", "title"])
def test_K07_03_K18_03_no_later_message_even_when_value_and_text_match(tmp_path, kind):
    svc = Service(Project(tmp_path / "复查.smartapp"))
    key = svc.db.create()
    run(svc, key, ASK, pair())
    run(svc, key, "标题改成东岸")
    run(svc, key, "撤销")
    run(svc, key, ASK, pair())
    run(svc, key, "标题改成东岸")
    assert not check(svc, key).error
    n, other = (2, 5) if kind == "title" else (1, 4)
    update(svc, key, n, lambda data: data["origins"][kind].update(turn=other))
    reject(svc, key, n)


@pytest.mark.parametrize("op", ["borrow", "remove", "replace"])
def test_K07_03_K18_03_renaming_cannot_change_an_equal_parameter_history(tmp_path, op):
    svc = Service(Project(tmp_path / "分支.smartapp"))
    key = svc.db.create()
    run(svc, key, ASK, pair())
    run(svc, key, ASK, pair())
    state = run(svc, key, "标题改成下一张")
    assert state["current"]["origins"]["threshold"]["turn"] == 2
    assert not check(svc, key).error

    def alter(data):
        if op == "remove":
            del data["origins"]
        elif op == "borrow":
            data["origins"]["threshold"]["turn"] = 1
        else:
            data["origins"]["band"] = {"source": "default", "reason": "重复值", "value": 1}

    update(svc, key, 3, alter)
    reject(svc, key, 3)
    assert svc.db.lineage(key, 2)[-1]["origins"]["threshold"]["turn"] == 2


def test_K07_03_repeated_undo_and_redo_keep_first_version_turn(tmp_path):
    svc = Service(Project(tmp_path / "后续.smartapp"))
    key = svc.db.create()
    first = run(svc, key, ASK, pair())["current"]
    run(svc, key, "阈值改为4")
    run(svc, key, "撤销")
    run(svc, key, "重做")
    run(svc, key, "撤销")
    run(svc, key, ASK, pair())
    assert not check(svc, key).error
    assert svc.db.lineage(key, 1)[0]["origins"] == first["origins"]
    update(svc, key, 1, lambda data: data["origins"]["threshold"].update(turn=6))
    reject(svc, key, 1)
