"""Only the project assigns version, parent and dataset identities."""

import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec import zh
from sa_spec.models import Issue
from sa_tools.project import ChatPosition, Project, ProjectRef
from sa_tools.registry import execute
from test_lineage import run


@pytest.mark.parametrize("key,value", [("version", 7), ("parent", 3), ("dataset", "different")])
@pytest.mark.parametrize("legacy", [True, False])
def test_K01_05_K18_03_nested_result_cannot_override_revision(tmp_path, key, value, legacy):
    project = Project(tmp_path / "图层.smartapp")
    service = Service(project)
    chat = project.create()
    version = run(service, chat, "用示例数据试试")["current"]
    ref = ProjectRef(project.path, chat)
    with sqlite3.connect(project.path) as db:
        db.execute(
            "UPDATE versions SET result=json_set(result,?,?) WHERE chat=?", (f"$.{key}", value, chat)
        )
        if legacy:
            db.execute("DELETE FROM actions WHERE chat=?", (chat,))
    # The chat can still be browsed using the correct row identity.
    assert project.read(chat)["current"] == version
    for action in ("project.audit", "project.lineage"):
        answer = execute(action, {}, [], workspace=ref)
        assert answer.error == "integrity" and not answer.result
    with pytest.raises(Issue, match="integrity"):
        project.read(chat, 1, review=True)
    result = run(service, chat, "把标题改成保留")
    assert result["current"] == version
    assert result["entries"][-1]["answer"] == zh.ERRORS["integrity"]
    assert run(service, chat, "撤销")["current"] is None
    retry = run(service, chat, "重做")
    assert not retry["current"] and retry["entries"][-1]["answer"] == zh.ERRORS["integrity"]


@pytest.mark.parametrize("key", ["version", "parent", "dataset"])
def test_K03_04_K01_05_no_partial_write_with_reserved_result_field(tmp_path, key):
    project = Project(tmp_path / "地图.smartapp")
    chat = project.create()
    run(Service(project), chat, "用示例数据试试")
    state = project.read(chat)
    original = state["current"]
    proposal = {k: v for k, v in original.items() if k not in {"version", "parent", "dataset"}}
    proposal[key] = original[key]
    with pytest.raises(Issue, match="integrity"):
        project.save(
            chat,
            {"user": "试算", "answer": ""},
            output=proposal,
            expected=ChatPosition.from_state(state),
        )
    assert project.read(chat) == state
    assert not project.read(chat, 2)["current"]
