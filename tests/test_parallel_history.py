"""Separate API instances must never commit results computed from an obsolete turn."""

import sqlite3
from contextlib import closing
from threading import Event

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_csv_points import table
from test_lineage import run
from test_ndvi import scene
from test_service import ready


def instances(path):
    first = Service(Project(path))
    second = Service(Project(path))
    key = first.db.create()
    run(first, key, "用示例数据试试")
    run(first, key, "改成 800 米")
    return first, second, key


def pause_save(monkeypatch, app):
    save = app.db.save
    arrived, resume = Event(), Event()

    def pause(*a, **kw):
        arrived.set()
        assert resume.wait(20)
        return save(*a, **kw)

    monkeypatch.setattr(app.db, "save", pause)
    return arrived, resume


@pytest.mark.parametrize("operation", ["撤销", "重做", "改成300米", "计算NDVI"])
def test_K03_04_K18_03_only_one_window_may_consume_the_same_step(tmp_path, monkeypatch, operation):
    path = tmp_path / "并行.smartapp"
    a, b, key = instances(path)
    if operation == "重做":
        run(a, key, "撤销")
        run(a, key, "撤销")
    arrived, resume = pause_save(monkeypatch, a)
    files = [scene()] if operation == "计算NDVI" else []
    a.submit(key, operation, files)
    try:
        assert arrived.wait(10)
        latest = run(b, key, operation if operation in ("撤销", "重做") else "标题改成保留这一版")
    finally:
        resume.set()
    blocked = ready(a, key)
    assert blocked["current"] == latest["current"]
    assert blocked["entries"] == latest["entries"]
    assert "对话" in blocked["warning"] and "未保存" in blocked["warning"]
    assert "warning" not in b.state(key)
    with closing(sqlite3.connect(a.db.path)) as db:
        assert db.execute("SELECT count(*) FROM inputs").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM rasters").fetchone()[0] == 0
    if operation == "撤销":
        assert latest["current"]["version"] == 1
        assert run(a, key, "重做")["current"]["version"] == 2
    if operation == "重做":
        assert latest["current"]["version"] == 1
        assert run(a, key, "重做")["current"]["version"] == 2
    assert "warning" not in run(a, key, "核对本次对话")
    assert execute("project.audit", {}, [], workspace=ProjectRef(a.db.path, key)).error is None


def test_K03_04_pending_choice_keeps_original_files_if_head_did_not_change(tmp_path, monkeypatch):
    path = tmp_path / "同一版本.smartapp"
    a, b, key = instances(path)
    arrived, resume = pause_save(monkeypatch, a)
    a.submit(key, "改成300米", [])
    try:
        assert arrived.wait(10)
        question = run(b, key, "转成经纬度", [table("id,x,y\nP01,3320113.397845,500000")])
        assert question["pending"]
    finally:
        resume.set()
    after = ready(a, key)
    assert after["pending"] == question["pending"]
    assert after["entries"] == question["entries"] and "warning" in after
    run(b, key, "NE")
    assert run(b, key, "EPSG:4547")["current"]["crs"] == 4490


def test_K03_04_different_chats_are_independent(tmp_path, monkeypatch):
    path = tmp_path / "不同会话.smartapp"
    a, b, key = instances(path)
    arrived, resume = pause_save(monkeypatch, a)
    a.submit(key, "改成300米", [])
    try:
        assert arrived.wait(10)
        other = b.db.create()
        assert run(b, other, "用示例数据试试")["current"]["version"] == 1
    finally:
        resume.set()
    result = ready(a, key)
    assert result["current"]["query"]["radius"] == 300 and "warning" not in result
