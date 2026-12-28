"""The reading actually used for an input is distinct from an offered choice."""

import base64
import hashlib
import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_csv_points import table
from test_declared_buffer import school
from test_gis import Q
from test_lineage import run
from test_site_columns import SELECTION, sites


@pytest.mark.parametrize("encoding", ["utf-8-sig", "gb18030"])
def test_K18_03_K01_05_record_columns_encoding_and_excluded_count(encoding):
    doc = table(
        "附记,北坐标,点号,东坐标,EPSG\n非坐标内容,3300000,P,500000,4547",
        encoding=encoding,
        codec="gb18030" if encoding == "gb18030" else None,
    )
    report = execute("gis.buffer", Q, [doc, school()[1]])
    reading = report.result["pointReadings"][0]
    assert reading == {
        "name": doc.name,
        "sha256": hashlib.sha256(base64.b64decode(doc.content)).hexdigest(),
        "key": "点号",
        "east": "东坐标",
        "north": "北坐标",
        "crsColumn": "EPSG",
        "ignored": 1,
        "encoding": encoding,
        "count": 1,
        "epsg": 4547,
    }
    assert "非坐标内容" not in str(reading)
    assert any("另有 1 列" in n for n in report.notices)
    chosen = execute("gis.buffer", Q, [sites(**SELECTION), school()[1]]).result["pointReadings"][0]
    assert chosen["key"] == "测站编码" and chosen["ignored"] == 1
    assert "pointReadings" not in execute("gis.buffer", Q, school()).result


def test_K01_05_K07_03_source_answer_xy_mapping_reopen_and_rename(tmp_path):
    root = tmp_path / "原列.smartapp"
    svc = Service(Project(root))
    k = svc.db.create()
    f = table("编号,X,Y,附加,说明\nP,3320113,500000,1,原始值")
    run(svc, k, "转成经纬度", [f])
    run(svc, k, "NE")
    result = run(svc, k, "EPSG:4547")["current"]
    reading = result["pointReadings"][0]
    assert reading["east"] == "Y" and reading["north"] == "X"
    assert reading["epsg"] == 4547 and reading["crsColumn"] is None and reading["ignored"] == 2
    svc = Service(Project(root))
    renamed = run(svc, k, "标题改成点位")["current"]
    assert renamed["pointReadings"] == [reading]
    sources = run(svc, k, "查看来源")["entries"][-1]["lineage"]
    assert sources[0]["sources"][0]["reading"] == sources[1]["sources"][0]["reading"] == reading
    assert "原始值" not in str(sources)
    with sqlite3.connect(svc.db.path) as db:
        db.execute(
            "UPDATE versions SET result=json_set(result,'$.pointReadings[0].sha256','wrong') WHERE num=1"
        )
    with pytest.raises(Issue, match="integrity"):
        svc.db.lineage(k, 2)
    assert execute("project.audit", {}, [], workspace=ProjectRef(svc.db.path, k)).error == "integrity"
