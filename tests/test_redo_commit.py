"""The visible history and the redo choices form a single change."""

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import ChatPosition
from test_lineage import run
from test_project_commit import install_fault, restore, snapshot, start


@pytest.mark.parametrize(
    "kind,event,body",
    [
        ("undo", "BEFORE INSERT ON redo", "SELECT RAISE(IGNORE)"),
        ("undo", "AFTER UPDATE ON chats", "UPDATE redo SET num=99 WHERE chat=NEW.id"),
        ("undo", "AFTER UPDATE ON chats", "DELETE FROM redo WHERE num=2"),
        ("redo", "AFTER UPDATE ON chats", "INSERT INTO redo(chat,num) VALUES(NEW.id,2)"),
        ("redo", "AFTER UPDATE ON chats", "UPDATE redo SET num=99 WHERE chat=NEW.id"),
        ("redo", "AFTER UPDATE ON chats", "DELETE FROM redo WHERE chat=NEW.id"),
        ("branch", "BEFORE DELETE ON redo", "SELECT RAISE(IGNORE)"),
        ("branch", "AFTER UPDATE ON chats", "INSERT INTO redo(chat,num) VALUES(NEW.id,1)"),
        ("chat", "AFTER UPDATE ON chats", "DELETE FROM redo WHERE chat=NEW.id"),
    ],
)
def test_K03_04_K18_03_restore_and_branch_check_final_redo_order(tmp_path, kind, event, body):
    project, key, state = start(tmp_path)
    options = {}
    if kind == "redo":
        state = run(Service(project), key, "撤销")
        assert state["current"] is None
        options = {"redo": True}
    elif kind == "undo":
        options = {"undo": True}
    elif kind == "branch":
        options = {
            "output": {
                k: v for k, v in state["current"].items() if k not in {"dataset", "version", "parent"}
            }
        }
    saved = snapshot(project)
    install_fault(project, event, body)
    with pytest.raises(Issue, match="integrity"):
        project.save(
            key, {"user": "继续", "answer": "完成"}, expected=ChatPosition.from_state(state), **options
        )
    assert saved == snapshot(project)
    restore(project)
    if kind == "redo":
        assert run(Service(project), key, "重做")["current"]["version"] == 1
    assert run(Service(project), key, "重做")["current"]["version"] == 2
