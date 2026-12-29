"""The three selected fields keep their original notation, independently of other fields."""

import hashlib
import sqlite3

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_csv_points import table
from test_declared_buffer import school
from test_lineage import run
from test_site_columns import SELECTION, sites


def sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("codec", ["gbk", "gb18030", "utf-8", "utf-8-sig"])
@pytest.mark.parametrize("newline", ["\r", "\n", "\r\n"])
def test_K01_05_K18_03_replay_column_selection(codec, newline):
    body = newline.join(
        ['备注, 北 ,"点,号",东', '私有,3.32e6,"001,甲",+00500001.20', '次行,3320001,"引""号",500002', ""]
    )
    doc = table(
        body,
        codec,
        site_key="点,号",
        site_east="东",
        site_north="北",
        source_epsg=4547,
        codec=None if codec.endswith("-sig") else codec,
    )
    before = doc.model_dump()
    result = execute("data.check", {}, [doc])
    assert not result.error and result.result["layers"][0]["count"] == 2
    raw = body.encode(codec)
    normalized = 'id,x,y\n"001,甲",+00500001.20,3.32e6\n"引""号",500002,3320001'.encode()
    assert result.result["pointDigests"] == [
        {
            "name": doc.name,
            "utf8Bytes": len(body.encode()),
            "utf8Sha256": sha(body.encode()),
            "normalizedBytes": len(normalized),
            "normalizedSha256": sha(normalized),
        }
    ]
    assert result.result["pointReadings"][0]["sha256"] == sha(raw)
    assert "私有" not in str(result)
    assert doc.model_dump() == before


def test_K01_05_K07_03_reordering_only_changes_whole_table_digest():
    files = [
        table("id,X,Y,EPSG\n01,3300000,500000,4547", xy_order="NE"),
        table("备注,N,EPSG,E,id\n其他,3300000,4547,500000,01"),
    ]
    one, two = [execute("data.check", {}, [f]).result["pointDigests"][0] for f in files]
    assert one["utf8Sha256"] != two["utf8Sha256"]
    assert one["normalizedSha256"] == two["normalizedSha256"] == sha(b"id,x,y\n01,500000,3300000")


@pytest.mark.parametrize(
    "damage", ["utf8Sha256", "utf8Bytes", "normalizedSha256", "normalizedBytes", "name"]
)
def test_K01_05_K18_03_verify_mapping_after_reopen_and_tampering(tmp_path, damage):
    root = tmp_path / "列摘要.smartapp"
    app = Service(Project(root))
    k = app.db.create()
    first = run(app, k, "学校周边500米缓冲", [sites(**SELECTION), school()[1]])["current"]
    digest = first["pointDigests"][0]
    assert digest["normalizedSha256"] == sha(b"id,x,y\n001,500000,3300000")
    app = Service(Project(root))
    latest = run(app, k, "改为50米")["current"]
    assert latest["pointDigests"] == [digest]
    for version in app.db.lineage(k, 2):
        csv = next(s for s in version["sources"] if s["name"].endswith(".csv"))
        assert csv["pointDigest"] == digest
    ref = ProjectRef(app.db.path, k)
    assert not execute("project.audit", {}, [], workspace=ref).error
    with sqlite3.connect(app.db.path) as db:
        db.execute(
            "UPDATE versions SET result=json_set(result,?,'changed') WHERE num=1",
            ("$.pointDigests[0]." + damage,),
        )
    assert execute("project.audit", {}, [], workspace=ref).error == "integrity"


def test_K01_05_earlier_versions_have_no_digest_even_with_cached_readings(tmp_path):
    app = Service(Project(tmp_path / "旧版本.smartapp"))
    k = app.db.create()
    run(app, k, "学校周边500米缓冲", [sites(**SELECTION), school()[1]])
    run(app, k, "改为50米")
    with sqlite3.connect(app.db.path) as db:
        db.execute("UPDATE versions SET result=json_remove(result,'$.pointDigests') WHERE num=1")
    records = app.db.lineage(k, 2)
    old, new = [next(s for s in v["sources"] if s["name"].endswith(".csv")) for v in records]
    assert "pointDigest" not in old and "pointDigest" in new and old["reading"] == new["reading"]
