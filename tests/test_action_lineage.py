"""Check that command history really describes each saved result and renamed version."""

import sqlite3
from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import COMMANDS, execute
from test_command_phrases import UTTERANCES
from test_lineage import run


@pytest.mark.parametrize("name", [n for n in UTTERANCES if COMMANDS[n].modifies])
def test_K01_05_K03_04_rename_only_changes_title(tmp_path, name):
    svc = Service(Project(tmp_path / "命令.smartapp"))
    k = svc.db.create()
    source, words = UTTERANCES[name]
    assert run(svc, k, words[0], source())["current"]
    assert run(svc, k, "标题改成独立复查")["current"]["version"] == 2
    assert run(svc, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 2
    assert [v["command"] for v in svc.db.lineage(k, 2)] == [name, "map.rename"]
    target = ProjectRef(svc.db.path, k)
    with closing(sqlite3.connect(svc.db.path)) as db, db:
        db.execute(
            "UPDATE actions SET command=? WHERE num=1",
            ("survey.fit" if name != "survey.fit" else "rs.change",),
        )
    for cmd, params in [
        ("project.audit", {}),
        ("project.lineage", {}),
        ("project.lineage", {"branches": True}),
    ]:
        assert execute(cmd, params, [], workspace=target).error == "integrity"


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE actions SET command='map.rename' WHERE num=1",
        "UPDATE actions SET command='' WHERE num=2",
        "UPDATE versions SET result=json_set(result,'$.count',99999) WHERE num=2",
        "UPDATE versions SET dataset=(SELECT dataset FROM versions WHERE num=3) WHERE num=2",
    ],
)
def test_K01_05_renamed_records_must_match_parent(tmp_path, sql):
    svc = Service(Project(tmp_path / "审核.smartapp"))
    k = svc.db.create()
    run(svc, k, "用示例数据试试")
    run(svc, k, "标题改成复查")
    run(svc, k, "用示例数据试试")
    with closing(sqlite3.connect(svc.db.path)) as db, db:
        db.execute(sql)
    ref = ProjectRef(svc.db.path, k)
    for cmd in ("project.audit", "project.lineage"):
        assert execute(cmd, {}, [], workspace=ref).error == "integrity"


@pytest.mark.parametrize("name", ["crs.utm", "crs.web"])
def test_K01_05_returning_to_original_geographic_input(tmp_path, name):
    svc = Service(Project(tmp_path / "原始经纬度.smartapp"))
    k = svc.db.create()
    source, words = UTTERANCES[name]
    assert run(svc, k, words[0], source())["current"]
    assert run(svc, k, "标题改成复核区")["current"]
    returned = run(svc, k, "转回经纬度")["current"]
    assert returned["sourceCrs"] == returned["crs"] == 4326
    assert returned["returnCommand"] == name
    assert svc.db.lineage(k, 3)[-1]["command"] == name
    ref = ProjectRef(svc.db.path, k)
    with closing(sqlite3.connect(svc.db.path)) as db, db:
        db.execute("UPDATE versions SET result=json_remove(result,'$.returnCommand') WHERE num=3")
    assert execute("project.audit", {}, [], workspace=ref).result["versions"] == 3
    with closing(sqlite3.connect(svc.db.path)) as db, db:
        other = "crs.web" if name == "crs.utm" else "crs.utm"
        db.execute("UPDATE actions SET command=? WHERE num=3", (other,))
    assert execute("project.lineage", {}, [], workspace=ref).error == "integrity"
