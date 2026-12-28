"""A review ticket belongs only to the exact project file that was inspected."""

import os
import shutil

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_lineage import run


def test_K01_09_no_clearing_replaced_project_even_if_history_is_equal(tmp_path):
    app = Service(Project(tmp_path / "原项目.smartapp"))
    key = app.db.create()
    result = run(app, key, "用示例数据试试")["current"]
    ticket = app.records()["ticket"]
    path = app.db.path
    backup = tmp_path / "原始副本.db"
    path.rename(backup)
    shutil.copyfile(backup, path)
    assert not path.samefile(backup)
    with pytest.raises(Issue, match="records_changed"):
        app.records(ticket)
    assert app.db.read(key)["current"] == result
    path.unlink()
    backup.rename(path)
    with pytest.raises(Issue, match="denied"):
        app.records(ticket)
    assert app.db.read(key)["current"] == result


def test_K01_09_review_cannot_clear_shared_database(tmp_path):
    app = Service(Project(tmp_path / "共享.smartapp"))
    key = app.db.create()
    ticket = app.records()["ticket"]
    duplicate = tmp_path / "另一项目.db"
    os.link(app.db.path, duplicate)
    with pytest.raises(Issue, match="records_changed"):
        app.records(ticket)
    with pytest.raises(Issue, match="records_changed"):
        app.records()
    duplicate.unlink()
    assert app.db.read(key)["id"] == key
    assert app.records(app.records()["ticket"])["cleared"] == 1
