"""A damaged layer can be set aside, never silently replaced."""

import base64
import hashlib
import sqlite3
from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_declared_buffer import school
from test_gpkg_parcels import multiple
from test_lineage import run


def damaged(extra=False):
    file = multiple()
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(base64.b64decode(file.content))
        db.executescript("""
        ALTER TABLE uncovered ADD COLUMN "村名" TEXT;
        UPDATE uncovered SET "村名"='私人姓名', geom=x'FF' WHERE fid=2;
        UPDATE uncovered SET "村名"='私人姓名' WHERE fid=1;
        """)
        if extra:
            db.executescript("""
            CREATE TABLE "旧地块" (fid INTEGER PRIMARY KEY, geom MULTIPOLYGON, "原编号" TEXT);
            INSERT INTO gpkg_contents(table_name,data_type,srs_id) VALUES ('旧地块','features',4547);
            INSERT INTO gpkg_geometry_columns VALUES('旧地块','geom','MULTIPOLYGON',4547,0,0);
            INSERT INTO "旧地块" SELECT fid,geom,parcel_id FROM uncovered;
            """)
        file.content = base64.b64encode(db.serialize()).decode()
    return file


@pytest.mark.parametrize("extra", [False, True])
@pytest.mark.parametrize("retry_id", [False, True])
def test_K01_03_K07_03_K18_03_retains_original_after_bad_layer(tmp_path, extra, retry_id):
    root = tmp_path / "重选图层.smartapp"
    svc = Service(Project(root))
    k = svc.db.create()
    doc = damaged(extra)
    original = doc.model_dump()
    prompt = run(svc, k, "学校周边500米缓冲，面积按公顷显示", [school()[0], doc])
    assert prompt["entries"][-1]["choiceKind"] == "gpkg_layer"
    run(svc, k, "uncovered")
    if retry_id:
        bad = run(svc, k, "村名")["entries"][-1]
        assert bad["choiceKind"] == "gpkg_id" and "村名" not in bad["choiceValues"]
        assert "私人姓名" not in str(bad)
    failed = run(svc, k, "parcel_id")
    assert not failed["current"] and failed["pending"]
    last = failed["entries"][-1]
    assert last["choiceKind"] == "gpkg_layer" and "第 2 行" in last["problems"][0]
    assert "uncovered" in last["answer"] and "图层" in last["answer"]
    assert set(last["choiceValues"]) == ({"田块", "旧地块"} if extra else {"田块"})
    assert not last.get("pickLayer")
    reopened = Service(Project(root))
    retry = run(reopened, k, "uncovered")["entries"][-1]
    assert retry["options"] == last["options"]
    if extra:
        run(reopened, k, "旧地块")
        again = run(reopened, k, "原编号")["entries"][-1]
        assert again["choiceValues"] == ["田块"]
    choosing = run(reopened, k, "田块")["entries"][-1]
    assert choosing["choiceKind"] == "gpkg_id" and "宗地号" in choosing["choiceValues"]
    final = run(reopened, k, "宗地号")["current"]
    assert final["version"] == 1 and final["origins"]["radius"]["turn"] == 1
    assert final["displayUnit"] == "公顷" and [r["id"] for r in final["rows"]] == ["地-001", "地-002"]
    (trace,) = reopened.db.lineage(k, 1)
    chosen = next(row for row in trace["sources"] if row["name"] == doc.name)
    assert chosen["gpkg_layer"] == "田块" and chosen["gpkg_id"] == "宗地号"
    assert chosen["sha256"] == hashlib.sha256(base64.b64decode(doc.content)).hexdigest()
    assert doc.model_dump() == original
