"""History references must stay scoped to the selected version after reopening."""

import json
import sqlite3

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_lineage import run
from test_ndvi import scene
from test_survey import sample
from test_uncovered import dataset


def history(root):
    s = Service(Project(root))
    k = s.db.create()
    run(s, k, "半径10米缓冲区", dataset())
    run(s, k, "导出地块覆盖包")
    run(s, k, "求NDVI", [scene()])
    run(s, k, "打包植被指数")
    run(s, k, "求四参数，EPSG:4547，椭球高", [sample()])
    run(s, k, "导出检查点成果包")
    run(s, k, "撤销")
    return s, k


@pytest.mark.parametrize(
    "key,field,bad",
    [
        ("surveyBundle", "version", 1),
        ("ndviBundle", "version", 4),
        ("bufferBundle", "version", True),
        ("ndviBundle", "pixels", 0),
        ("surveyBundle", "checks", 2),
        ("bufferBundle", "parcels", True),
        ("bufferBundle", "uncovered", True),
        ("surveyBundle", "sha256", "x" * 64),
        ("ndviBundle", "sha256", "a" * 63),
        ("bufferBundle", "archive", "do-not-store"),
    ],
)
def test_K01_05_archive_references_do_not_cross_versions(tmp_path, key, field, bad):
    s, k = history(tmp_path / "核对.smartapp")
    ref = ProjectRef(s.db.path, k)
    assert not execute("project.audit", {}, [], workspace=ref).error
    with sqlite3.connect(s.db.path) as db:
        entries = json.loads(db.execute("SELECT entries FROM chats WHERE id=?", (k,)).fetchone()[0])
        entry = next(e for e in entries if key in e)
        entry[key][field] = bad
        db.execute("UPDATE chats SET entries=? WHERE id=?", (json.dumps(entries), k))
    assert execute("project.audit", {}, [], workspace=ref).error == "integrity"
    assert execute("project.lineage", {"branches": True}, [], workspace=ref).error == "integrity"


def test_K01_05_detached_archives_remain_verifiable(tmp_path):
    s, k = history(tmp_path / "分支.smartapp")
    new = run(s, k, "把标题改成地表植被")["current"]
    assert new["version"] == 4 and new["parent"] == 2
    report = run(s, k, "核对本次对话")["entries"][-1]["audit"]
    assert report["versions"] == 4 and report["archiveReferences"] == 3
    assert run(s, k, "查看版本树")["entries"][-1]["branches"][2]["status"] == "detached"
