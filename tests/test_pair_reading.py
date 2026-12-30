"""Verify the text actually read for both groups, separately from the original file."""

import base64
import hashlib
import sqlite3

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_csv_points import table
from test_helmert import Q as SPATIAL
from test_helmert import sample as spatial_table
from test_lineage import run
from test_survey import Q, survey_points


def fixture(spatial=False, encoding="gb18030", newline="\r\n"):
    if spatial:
        text = base64.b64decode(spatial_table().content).decode("utf-8-sig")
    else:
        text = survey_points()
    records = text.splitlines()
    records[1] = '"标志,001",' + records[1].split(",", 1)[1]
    text = newline.join(records) + newline
    doc = table(text, encoding, codec=None if encoding == "utf-8-sig" else encoding)
    data = text.encode()
    return doc, {
        "name": doc.name,
        "encoding": encoding,
        "utf8Bytes": len(data),
        "utf8Sha256": hashlib.sha256(data).hexdigest(),
    }


@pytest.mark.parametrize("spatial", [False, True])
@pytest.mark.parametrize("encoding", ["gbk", "gb18030", "utf-8", "utf-8-sig"])
@pytest.mark.parametrize("newline", ["\n", "\r", "\r\n"])
def test_K18_03_K01_05_pair_reading_preserves_physical_file(spatial, encoding, newline):
    doc, expected = fixture(spatial, encoding, newline)
    first = doc.model_dump()
    pair = execute("data.check", {}, [doc])
    assert not pair.error and not pair.result["issues"]
    assert pair.result["layers"][0]["pairReading"] == expected
    reply = execute("survey.helmert", SPATIAL, [doc]) if spatial else execute("survey.fit", Q, [doc])
    assert not reply.error and reply.result["pairReading"] == expected
    assert doc.model_dump() == first
    assert "标志" not in str(expected)


def project(path):
    app = Service(Project(path))
    k = app.db.create()
    doc, expected = fixture()
    run(app, k, "求四参数，EPSG:4547，椭球高", [doc])
    second = run(app, k, "标题改成转换")["current"]
    assert second["pairReading"] == expected
    return k, doc, expected


@pytest.mark.parametrize("key", ["encoding", "utf8Bytes", "utf8Sha256", "name"])
def test_K01_05_K18_03_check_parent_readings_when_archiving(tmp_path, key):
    path = tmp_path / "原始表格.smartapp"
    k, doc, expected = project(path)
    app = Service(Project(path))
    history = run(app, k, "查看来源")["entries"][-1]["lineage"]
    assert len(history) == 2
    for version in history:
        (source,) = version["sources"]
        assert source["sha256"] == hashlib.sha256(base64.b64decode(doc.content)).hexdigest()
        assert source["pairReading"] == expected and "标志" not in str(source)
    ref = ProjectRef(app.db.path, k)
    assert not execute("survey.archive", {}, [], workspace=ref).error
    with sqlite3.connect(app.db.path) as db:
        db.execute(
            "UPDATE versions SET result=json_set(result,?,'wrong') WHERE num=1",
            ("$.pairReading." + key,),
        )
    for command in ["survey.archive", "project.audit", "project.lineage"]:
        response = execute(command, {}, [], workspace=ref)
        assert response.error == "integrity" and not response.result


def test_K01_05_K18_03_legacy_pairs_do_not_gain_metadata_or_change_download(tmp_path):
    path = tmp_path / "旧版.smartapp"
    k, doc, expected = project(path)
    app = Service(Project(path))
    ref = ProjectRef(app.db.path, k)
    command = "survey.archive"
    before = execute(command, {"version": 1}, [], workspace=ref).result["sha256"]
    with sqlite3.connect(app.db.path) as db:
        # The rename is a copy of its parent except for the title.
        db.execute("UPDATE versions SET result=json_remove(result,'$.pairReading')")
    assert all("pairReading" not in v["sources"][0] for v in app.db.lineage(k, 2))
    run(app, k, "求四参数，EPSG:4547，椭球高", [doc])
    old, renamed, new = app.db.lineage(k, 3)
    assert "pairReading" not in old["sources"][0] and "pairReading" not in renamed["sources"][0]
    assert new["sources"][0]["pairReading"] == expected
    assert execute(command, {"version": 1}, [], workspace=ref).result["sha256"] == before
