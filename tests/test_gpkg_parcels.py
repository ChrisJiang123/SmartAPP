import base64
import hashlib
import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_cli import invoke
from test_declared_buffer import school
from test_geopackage import package
from test_gis import Q
from test_lineage import run


def inputs(sql="", field="parcel_id", name="uncovered"):
    doc = package(sql)
    doc.gpkg_layer = name
    doc.gpkg_id = field
    return [school()[0], doc]


def multiple():
    return package("""
    CREATE TABLE "田块" (fid INTEGER PRIMARY KEY, geom MULTIPOLYGON, "宗地号" TEXT);
    INSERT INTO gpkg_contents(table_name,data_type,srs_id) VALUES ('田块','features',4547);
    INSERT INTO gpkg_geometry_columns VALUES('田块','geom','MULTIPOLYGON',4547,0,0);
    INSERT INTO "田块" SELECT fid, geom, '地-' || parcel_id FROM uncovered;
    """)


def test_K01_02_K18_03_read_parcels_uses_selected_id():
    data = inputs()
    original = data[1].content
    response = execute("gis.buffer", Q, data)
    assert [row["id"] for row in response.result["rows"]] == ["001", "002"]
    assert response.result["covered"] == pytest.approx(20000)
    assert data[1].content == original
    assert any("parcel_id" in s and "uncovered" in s for s in response.notices)
    alt = execute("gis.near", Q, inputs(field="fid"))
    assert [row["id"] for row in alt.result["rows"]] == ["1", "2"]
    assert execute("gis.buffer", Q | {"source": 4490, "epsg": 4547}, data).error == "source_conflict"


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE uncovered SET geom=x'00';",
        "UPDATE uncovered SET geom=CAST(substr(geom,1,3)||x'11'||substr(geom,5) AS BLOB);",
        "UPDATE uncovered SET geom=CAST(substr(geom,1,4)||x'00000000'||substr(geom,9) AS BLOB);",
        "UPDATE uncovered SET geom=CAST(geom||x'FF' AS BLOB);",
        "UPDATE uncovered SET geom=substr(geom,1,88);",
        "UPDATE uncovered SET parcel_id='001';",
        "UPDATE uncovered SET parcel_id=' ';",
        "DELETE FROM uncovered;",
        "UPDATE gpkg_contents SET srs_id=4326;",
        "UPDATE gpkg_geometry_columns SET geometry_type_name='POLYGON';",
    ],
)
def test_K01_03_invalid_rows_block_the_whole_result(sql):
    outcome = execute("gis.buffer", Q, inputs(sql))
    assert outcome.error and not outcome.result and outcome.outcome == "projectUnchanged"


def test_K01_03_only_catalogued_fields_and_layer():
    for data in [inputs(field="area_m2"), inputs(field="unknown"), inputs(name="unknown")]:
        result = execute("gis.near", Q, data)
        assert result.error and not result.result
    req = execute("gis.near", Q, [school()[0], package()])
    assert req.choice["kind"] == "gpkg_id" and list(req.choice["options"]) == ["fid", "parcel_id"]


def test_K07_03_K01_05_choose_after_reopen_then_revise(tmp_path):
    path = tmp_path / "图层.smartapp"
    doc = multiple()
    app = Service(Project(path))
    k = app.db.create()
    waiting = run(app, k, "学校周围500米缓冲，源 EPSG:4547", [school()[0], doc])
    assert "计算投影" in waiting["entries"][-1]["answer"]
    prompt = run(app, k, "EPSG:4526")["entries"][-1]
    assert prompt["choiceKind"] == "gpkg_layer"
    assert "田块" in str(prompt["options"])
    assert run(app, k, "未登记")["pending"]
    app = Service(Project(path))
    fields = run(app, k, "田块")["entries"][-1]
    assert fields["choiceKind"] == "gpkg_id" and "宗地号" in str(fields["options"])
    app = Service(Project(path))
    done = run(app, k, "宗地号")["current"]
    assert done["crs"] == 4526 and done["origins"]["epsg"]["turn"] == 2
    assert [r["id"] for r in done["rows"]] == ["地-001", "地-002"]
    assert run(app, k, "改成50米")["current"]["count"] == 1
    assert run(app, k, "撤回")["current"] == done
    traces = run(app, k, "查看来源")["entries"][-1]["lineage"]
    record = next(s for s in traces[0]["sources"] if s["name"] == doc.name)
    assert record["gpkg_id"] == "宗地号" and record["gpkg_layer"] == "田块"
    assert record["sha256"] == hashlib.sha256(base64.b64decode(doc.content)).hexdigest()


def test_K03_06_select_geopackage_with_cli(tmp_path):
    site, doc = inputs()
    f = tmp_path / site.name
    p = tmp_path / doc.name
    f.write_text(site.content, encoding="utf-8")
    p.write_bytes(base64.b64decode(doc.content))
    args = (
        "gis.near",
        "--input",
        str(p),
        str(f),
        "--params",
        json.dumps(Q),
        "--gpkg-layer",
        "uncovered",
        "--gpkg-id",
        "parcel_id",
    )
    status, reply = invoke(*args)
    assert status == 0 and reply["results"][0]["result"]["count"] == 2
    assert p.read_bytes() == base64.b64decode(doc.content)
