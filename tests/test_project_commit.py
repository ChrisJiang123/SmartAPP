"""Read back the final rows in the same transaction as the new version."""

from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import ChatPosition, Project
from test_lineage import run
from test_ndvi import scene


def snapshot(project):
    with closing(project.connect()) as db:
        return {
            table: [tuple(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")]
            for table in (
                "chats",
                "versions",
                "inputs",
                "source_hashes",
                "actions",
                "rasters",
                "vector_exports",
                "redo",
            )
        }


def start(tmp_path):
    project = Project(tmp_path / "对话.smartapp")
    app = Service(project)
    key = project.create()
    run(app, key, "用示例数据试试")
    run(app, key, "改为100米")
    state = run(app, key, "撤销")
    assert state["current"]["version"] == 1
    return project, key, state


def install_fault(project, event, body):
    # Use only the fixture's own database. Simulate an omitted or changed
    # write on the last statement, after any early checks would have run.
    with closing(project.connect()) as db, db:
        db.execute(f"CREATE TRIGGER changed {event} BEGIN {body}; END")


def restore(project):
    with closing(project.connect()) as db, db:
        db.execute("DROP TRIGGER changed")


@pytest.mark.parametrize(
    "event,body",
    [
        ("BEFORE INSERT ON versions", "SELECT RAISE(IGNORE)"),
        ("BEFORE INSERT ON actions", "SELECT RAISE(IGNORE)"),
        ("BEFORE UPDATE ON chats", "SELECT RAISE(IGNORE)"),
        ("AFTER UPDATE ON chats", "UPDATE versions SET result='{}' WHERE num=NEW.head"),
        ("AFTER UPDATE ON chats", "UPDATE versions SET dataset='other' WHERE num=NEW.head"),
        ("AFTER UPDATE ON chats", "UPDATE versions SET parent=0 WHERE num=NEW.head"),
        ("AFTER UPDATE ON chats", "UPDATE actions SET command='other' WHERE num=NEW.head"),
        ("AFTER UPDATE ON chats", "UPDATE chats SET label='other' WHERE id=NEW.id"),
        ("AFTER UPDATE ON chats", "UPDATE chats SET entries='[]' WHERE id=NEW.id"),
        ("AFTER UPDATE ON chats", "UPDATE chats SET head=0 WHERE id=NEW.id"),
        ("AFTER UPDATE ON chats", "UPDATE chats SET pending='other' WHERE id=NEW.id"),
        ("AFTER UPDATE ON chats", "UPDATE chats SET touched=0 WHERE id=NEW.id"),
    ],
)
def test_K01_04_K18_03_failed_commit_leaves_no_new_version_or_attachments(tmp_path, event, body):
    project, key, state = start(tmp_path)
    saved = snapshot(project)
    install_fault(project, event, body)
    result = {k: v for k, v in state["current"].items() if k not in {"dataset", "version", "parent"}}
    with pytest.raises(Issue, match="integrity"):
        project.save(
            key,
            {"user": "再算一次", "answer": "完成"},
            expected=ChatPosition.from_state(state),
            output=result,
            files=[scene()],
        )
    assert saved == snapshot(project)
    restore(project)
    assert run(Service(project), key, "重做")["current"]["version"] == 2


def test_K01_05_K18_03_rejected_save_reports_no_spurious_success(tmp_path):
    project, key, state = start(tmp_path)
    install_fault(project, "BEFORE INSERT ON actions", "SELECT RAISE(IGNORE)")
    rejected = run(Service(project), key, "求NDVI", [scene()])
    assert rejected["current"] == state["current"]
    assert "核对备份" in rejected["entries"][-1]["answer"]
    assert "version" not in rejected["entries"][-1]
    assert not snapshot(project)["rasters"]
    restore(project)
    assert run(Service(project), key, "求NDVI", [scene()])["current"]["version"] == 3
