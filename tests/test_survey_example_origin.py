"""Recognise the complete point set without storing the external sample in this repository."""

import base64
import csv
import hashlib
import io
import json
import sqlite3

import pytest
from sa_agent.work import Service
from sa_data import survey
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_csv_points import table
from test_lineage import run
from test_survey import Q, survey_points
from test_survey_bundle import unpack


def example(monkeypatch, change=None, *, reordered=False):
    # Independent synthetic set to exercise the detector and output without publishing trial rows.
    names, *rows = list(csv.reader(io.StringIO(survey_points())))
    rows.append(["next", "check", "500620", "3320112", "20", "500622", "3320114", "21"])
    reference = sorted([[item[0], item[1], *map(float, item[2:])] for item in rows])
    raw = json.dumps(reference, separators=(",", ":")).encode()
    monkeypatch.setattr(survey, "EXAMPLE_DIGEST", hashlib.sha256(raw).hexdigest())
    if change is not None:
        change(rows)
    stream = io.StringIO(newline="")
    if reordered:
        csv.writer(stream, quoting=csv.QUOTE_ALL, lineterminator="\n").writerows(
            line[::-1] for line in [names, *reversed(rows)]
        )
    else:
        csv.writer(stream).writerows([names, *rows])
    return table(stream.getvalue())


@pytest.mark.parametrize("reordered", [False, True])
def test_K18_03_K01_05_detect_example_on_preview_check_fit_and_rename(monkeypatch, tmp_path, reordered):
    doc = example(monkeypatch, reordered=reordered)
    before = doc.model_dump()
    for cmd in ("data.summary", "data.check"):
        reply = execute(cmd, {}, [doc])
        assert not reply.error and reply.result["layers"][0]["demo"]
        assert "示例" in reply.result["summary"]
    reply = execute("survey.fit", Q, [doc])
    assert not reply.error and reply.result["demo"] and "示例" in str(reply.notices)
    root = tmp_path / "来源.smartapp"
    app = Service(Project(root))
    key = app.db.create()
    first = run(app, key, "求四参数，EPSG:4547，椭球高", [doc])
    assert first["current"]["demo"] and "示例" in str(first["entries"][-1]["notices"])
    app = Service(Project(root))
    assert run(app, key, "标题改成试算")["current"]["demo"]
    assert all(row["demo"] for row in app.db.lineage(key, 2))
    packed = execute("survey.archive", {}, [], workspace=ProjectRef(app.db.path, key))
    assert "示例" in str(packed.notices)
    transform, checks, positions = unpack(base64.b64decode(packed.result["archive"]))
    assert transform["sample_only"] is True and len(checks) == len(positions) == 5
    assert doc.model_dump() == before


@pytest.mark.parametrize(
    "field,new_value",
    [
        (0, "different"),
        (1, "control"),
        (2, "500621"),
        (3, "3320113"),
        (4, "21"),
        (5, "500623"),
        (6, "3320115"),
        (7, "22"),
    ],
)
def test_K18_03_changed_value_or_role_is_not_the_original_example(monkeypatch, field, new_value):
    doc = example(monkeypatch, lambda rows: rows[-1].__setitem__(field, new_value))
    checked = execute("data.check", {}, [doc])
    assert not checked.result["layers"][0].get("demo")
    fit = execute("survey.fit", Q, [doc])
    assert not fit.error and not fit.result.get("demo")
    assert "示例" not in str(fit.notices)


def test_K18_03_new_origin_marker_rechecked_before_download(monkeypatch, tmp_path):
    doc = example(monkeypatch)
    app = Service(Project(tmp_path / "复核.smartapp"))
    key = app.db.create()
    run(app, key, "求四参数，EPSG:4547，椭球高", [doc])
    with sqlite3.connect(app.db.path) as db:
        row = json.loads(db.execute("SELECT result FROM versions").fetchone()[0])
        row["demo"] = False
        db.execute("UPDATE versions SET result=?", (json.dumps(row),))
    blocked = execute("survey.archive", {}, [], workspace=ProjectRef(app.db.path, key))
    assert blocked.error == "integrity" and not blocked.result


def test_K18_03_preserve_previous_download_for_a_record_before_origin_checks(monkeypatch, tmp_path):
    doc = example(monkeypatch)
    app = Service(Project(tmp_path / "旧项目.smartapp"))
    key = app.db.create()
    run(app, key, "求四参数，EPSG:4547，椭球高", [doc])
    with sqlite3.connect(app.db.path) as db:
        row = json.loads(db.execute("SELECT result FROM versions").fetchone()[0])
        row.pop("exampleChecked")
        row["demo"] = False
        db.execute("UPDATE versions SET result=?", (json.dumps(row),))
    old = execute("survey.archive", {}, [], workspace=ProjectRef(app.db.path, key))
    assert not old.error and "示例" in str(old.notices)
    previous = unpack(base64.b64decode(old.result["archive"]))[0]
    assert "sample_only" not in previous
    assert not app.db.read(key)["current"]["demo"]
