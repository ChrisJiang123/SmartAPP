import hashlib
import shutil
import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import sample_files
from test_service import ready


def test_K01_01_K01_04_K01_05_copy_and_check(tmp_path):
    folder = tmp_path / "项目 1.smartapp"
    app = Service(Project(folder))
    chat = app.db.create()
    inputs = sample_files()
    inputs[0].content = "\ufeff" + inputs[0].content
    digest = hashlib.sha256(inputs[0].content.encode()).hexdigest()
    app.submit(chat, "500米", inputs)
    original = ready(app, chat)["current"]
    app.submit(chat, "我要那个缓冲区分析", [])
    updated = ready(app, chat)["current"]
    copy = tmp_path / "复制.smartapp"
    shutil.copytree(folder, copy)
    assert all((copy / p).exists() for p in ["data", "deliverables", "agents", "project.db"])
    portable = Project(copy)
    assert portable.read(chat)["current"] == updated
    log = portable.lineage(chat, 2)
    assert [v["command"] for v in log] == ["gis.near", "gis.buffer"]
    assert log[0]["sources"][0]["sha256"] == digest
    assert log[0]["params"]["radius"] == 500
    assert portable.files(original["dataset"])[0] == inputs
    with sqlite3.connect(copy / "project.db") as db:
        db.execute("UPDATE inputs SET files='[]'")
    with pytest.raises(Issue, match="integrity"):
        portable.files(original["dataset"])
    assert app.db.files(original["dataset"])[0] == inputs


def test_K01_01_upgrade_preserves_source(tmp_path):
    source = tmp_path / "project.smartapp"
    with sqlite3.connect(source) as db:
        db.execute(
            "CREATE TABLE chats(id TEXT PRIMARY KEY,label TEXT,touched INTEGER,head INTEGER,pending TEXT,entries TEXT)"
        )
        db.execute("INSERT INTO chats VALUES('one','test',123,0,NULL,'[]')")
    data = source.read_bytes()
    new = Project(tmp_path / "SmartApp.smartapp", legacy=source)
    assert new.chats()[0]["id"] == "one"
    assert source.read_bytes() == data
    k = new.create()
    reopened = Project(tmp_path / "SmartApp.smartapp", legacy=source)
    assert k in [c["id"] for c in reopened.chats()]


def test_K03_04_redo_after_restart_and_branch(tmp_path):
    folder = tmp_path / "多版本.smartapp"
    app = Service(Project(folder))
    key = app.db.create()

    def send(sentence):
        app.submit(key, sentence, [])
        return ready(app, key)["current"]

    a = send("用示例数据试试")
    b = send("改成八百米")
    assert send("撤销") == a
    assert send("撤销") is None
    app = Service(Project(folder))
    assert send("重做") == a
    assert send("恢复上一操作") == b
    assert send("撤销") == a
    c = send("改为一公里")
    assert c["version"] == 3 and c["parent"] == 1
    assert send("重做") == c
    assert app.db.read(key, 2)["current"] == b
