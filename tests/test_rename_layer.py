"""Renaming must not certify a corrupted layer or absorb another payload."""

import json
import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec import zh
from sa_spec.models import Issue
from sa_tools.project import ChatPosition
from test_layer_binding import history, read
from test_lineage import run


@pytest.mark.parametrize(
    "kind,version,field",
    [
        ("ndvi", 2, "$.stats.mean"),
        ("change", 2, "$.rates.validPercent"),
        ("buffer", 3, "$.rows[0].covered"),
    ],
)
@pytest.mark.parametrize("change", ["value", "file", "duplicate"])
def test_K01_05_K18_03_rename_rechecks_existing_layer(tmp_path, kind, version, field, change):
    project, key = history(tmp_path, kind)
    good = read(project, key, version - 1, kind)
    with sqlite3.connect(project.path) as db:
        record = db.execute(
            "SELECT result FROM versions WHERE chat=? AND num=?", (key, version)
        ).fetchone()[0]
        if change == "value":
            db.execute(
                "UPDATE versions SET result=json_set(result,?,90001) WHERE chat=? AND num=?",
                (field, key, version),
            )
        elif change == "duplicate":
            db.execute(
                "UPDATE versions SET result=? WHERE chat=? AND num=?",
                ('{"query":{},' + record[1:], key, version),
            )
        else:
            table, ref = ("vector_exports", "gpkgId") if kind == "buffer" else ("rasters", "rasterId")
            db.execute(
                f"UPDATE {table} SET content=? WHERE sha256=?", (b"unexpected", json.loads(record)[ref])
            )
    service = Service(project)
    state = run(service, key, "把标题改成岸线")
    assert state["current"]["version"] == version
    assert state["entries"][-1]["answer"] == zh.ERRORS["integrity"]
    assert not state["entries"][-1].get("resultStamp")
    assert not project.read(key, version + 1)["current"]
    assert run(service, key, "撤销")["current"]["version"] == version - 1
    assert read(project, key, version - 1, kind) == good


def test_K01_05_K03_04_save_rejects_other_measurements_even_with_intact_parent(tmp_path):
    project, key = history(tmp_path, "ndvi")
    state = project.read(key)
    changed = {k: v for k, v in state["current"].items() if k not in {"dataset", "version", "parent"}}
    changed["query"]["title"] = "测试"
    changed["stats"]["mean"] = 91
    with pytest.raises(Issue, match="integrity"):
        project.save(
            key,
            {"user": "标题改成测试", "answer": ""},
            expected=ChatPosition(len(state["entries"]), 2, state["pending"]),
            output=changed,
            command="map.rename",
        )
    assert project.read(key)["current"]["version"] == 2
    assert project.read(key)["entries"] == state["entries"]
