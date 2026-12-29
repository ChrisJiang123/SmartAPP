"""A saved layer must refer to the same measurements that are still displayed."""

import json
import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_layer_binding import history, read
from test_lineage import run


@pytest.mark.parametrize(
    "kind,version,field",
    [
        ("change", 2, "$.rates.validPercent"),
        ("change", 2, "$.metrics[1][1]"),
        ("change", 2, "$.stats.stable"),
        ("change", 2, "$.validity.rows[0].grid_percent"),
        ("ndvi", 2, "$.stats.mean"),
        ("ndvi", 2, "$.pixelReport[0][1]"),
        ("ndvi", 2, "$.query.red_band"),
        ("buffer", 3, "$.rows[0].covered"),
        ("buffer", 3, "$.query.radius"),
    ],
)
def test_K01_05_K18_03_download_checks_record_and_file(tmp_path, kind, version, field):
    project, key = history(tmp_path, kind)
    ref = ProjectRef(project.path, key)
    prior = read(project, key, version - 1, kind)
    assert read(project, key, version, kind)
    assert not execute("project.audit", {}, [], workspace=ref).error
    with sqlite3.connect(project.path) as db:
        db.execute(
            "UPDATE versions SET result=json_set(result,?,987654) WHERE chat=? AND num=?",
            (field, key, version),
        )
    with pytest.raises(Issue, match="integrity"):
        read(project, key, version, kind)
    for action in ("project.audit", "project.lineage"):
        assert execute(action, {}, [], workspace=ref).error == "integrity"
    assert read(project, key, version - 1, kind) == prior


@pytest.mark.parametrize("kind", ["ndvi", "change", "buffer"])
def test_K01_05_K18_03_keep_legacy_file_only_receipts_on_rename(tmp_path, kind):
    project, key = history(tmp_path, kind)
    ref = ProjectRef(project.path, key)
    n = 3 if kind == "buffer" else 2
    original = read(project, key, n, kind)
    with sqlite3.connect(project.path) as db:
        entries = json.loads(db.execute("SELECT entries FROM chats WHERE id=?", (key,)).fetchone()[0])
        for entry in entries:
            if "layerStamp" in entry:
                assert len(entry.pop("resultStamp")) == 64
        db.execute("UPDATE chats SET entries=? WHERE id=?", (json.dumps(entries), key))
    assert not execute("project.audit", {}, [], workspace=ref).error
    assert read(project, key, n, kind) == original
    state = run(Service(project), key, "把标题改成河岸")
    assert state["current"]["version"] == n + 1 and state["entries"][-1]["resultStamp"]
    assert read(project, key, n + 1, kind) == original
    assert not execute("project.audit", {}, [], workspace=ref).error


def test_K01_05_K18_03_duplicate_saved_fields_do_not_select_different_layers(tmp_path):
    project, key = history(tmp_path, "ndvi")
    ref = ProjectRef(project.path, key)
    with sqlite3.connect(project.path) as db:
        row = db.execute("SELECT result FROM versions WHERE chat=? AND num=1", (key,)).fetchone()[0]
        duplicate = '{"stats":{},' + row[1:]
        assert json.loads(duplicate) == json.loads(row)
        db.execute("UPDATE versions SET result=? WHERE chat=? AND num=1", (duplicate, key))
    assert execute("project.audit", {}, [], workspace=ref).error == "integrity"
    with pytest.raises(Issue, match="integrity"):
        read(project, key, 1, "ndvi")
