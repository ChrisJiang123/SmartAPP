"""Read the GeoPackage directory separately from any geometry or user attributes."""

import base64
import hashlib
import io
import json
import sqlite3
from contextlib import closing
from zipfile import ZipFile

import pytest
from sa_agent.work import Service
from sa_data.uncovered import layer
from sa_spec.models import File
from sa_tools.project import Project, fingerprint
from sa_tools.registry import describe, execute
from shapely.geometry import MultiPolygon, box
from test_cli import invoke
from test_lineage import run


def package(sql="", name="地块.gpkg"):
    area = MultiPolygon([box(500000, 3300000, 500100, 3300100)])
    other = MultiPolygon([box(500200, 3300000, 500300, 3300100)])
    raw = base64.b64decode(layer(4547, [("001", area), ("002", other)]))
    if sql:
        with closing(sqlite3.connect(":memory:")) as db:
            db.deserialize(raw)
            db.executescript(sql)
            db.commit()
            raw = db.serialize()
    return File(name=name, content=base64.b64encode(raw).decode())


def test_K01_02_K18_03_directory_does_not_read_rows():
    file = package("UPDATE uncovered SET geom=x'01', parcel_id='hidden';")
    data = base64.b64decode(file.content)
    r = execute("data.gpkg_catalog", {}, [file])
    assert not describe("data.gpkg_catalog")["modifies"]
    assert r.outcome == "unchanged" and "hidden" not in str(r)
    catalog = r.result["catalog"]
    assert catalog["candidates"] == 1 and len(catalog["layers"]) == 1
    item = catalog["layers"][0]
    assert item["name"] == "uncovered" and item["geometry"] == "MULTIPOLYGON"
    assert item["epsg"] == 4547 and item["extent"] == [500000, 3300000, 500300, 3300100]
    assert item["id_fields"] == ["fid", "parcel_id"] and not item["issues"]
    assert catalog["sha256"] == fingerprint([file])[0]["sha256"] == hashlib.sha256(data).hexdigest()
    preview = execute("data.summary", {}, [file])
    assert not preview.result["issues"] and "1 个矢量图层" in preview.result["summary"]
    assert "hidden" not in str(preview) and "未读取" in preview.result["summary"]
    assert base64.b64decode(file.content) == data


def test_K02_02_local_id_is_not_epsg():
    src = package(
        "UPDATE gpkg_spatial_ref_sys SET srs_id=8888 WHERE srs_id=4547;"
        "UPDATE gpkg_contents SET srs_id=8888; UPDATE gpkg_geometry_columns SET srs_id=8888;"
    )
    result = execute("data.gpkg_catalog", {"source": 4547}, [src]).result["catalog"]
    assert result["layers"][0]["epsg"] == 4547 and result["layers"][0]["srs_id"] == 8888
    assert result["candidates"] == 1
    mismatch = execute("data.gpkg_catalog", {"source": 4548}, [src]).result["catalog"]
    assert mismatch["candidates"] == 0 and "4548" in mismatch["layers"][0]["issues"][0]


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE gpkg_geometry_columns SET geometry_type_name='POINT';",
        "UPDATE gpkg_geometry_columns SET z=1;",
        "UPDATE gpkg_geometry_columns SET m=2;",
        "UPDATE gpkg_geometry_columns SET column_name='wrong';",
        "DELETE FROM gpkg_geometry_columns;",
        "UPDATE gpkg_contents SET min_x=max_x+1;",
        "UPDATE gpkg_contents SET min_x=NULL;",
        "UPDATE gpkg_contents SET srs_id=4326;",
        "UPDATE gpkg_spatial_ref_sys SET organization_coordsys_id=4546 WHERE srs_id=4547;",
        "UPDATE gpkg_spatial_ref_sys SET definition='undefined' WHERE srs_id=4547;",
        "UPDATE gpkg_spatial_ref_sys SET organization='private' WHERE srs_id=4547;",
        "DROP TABLE uncovered;CREATE VIEW uncovered AS SELECT 2 AS fid;",
    ],
)
def test_K01_03_ineligible_layer_remains_visible(sql):
    doc = package(sql)
    response = execute("data.gpkg_catalog", {}, [doc])
    catalog = response.result["catalog"]
    assert not catalog["candidates"] and catalog["layers"][0]["issues"]
    assert execute("data.summary", {}, [doc]).result["issues"]


def test_K01_03_container_failures_are_not_silent():
    raw = base64.b64decode(package().content)
    for bad in [
        raw[:50],
        raw + b"!",
        raw + b"\0" * 4096,
        b"bad",
        raw[:18] + b"\2\2" + raw[20:],
        raw[:68] + b"XXXX" + raw[72:],
    ]:
        doc = File(name="重命名.gpkg", content=base64.b64encode(bad).decode())
        r = execute("data.gpkg_catalog", {}, [doc])
        assert r.error == "gpkg_input" and r.notices and not r.result
        assert execute("data.summary", {}, [doc]).result["issues"] == ["gpkg_input"]
    malformed = package("DROP TABLE gpkg_geometry_columns;")
    assert execute("data.gpkg_catalog", {}, [malformed]).error == "gpkg_input"
    assert execute("data.gpkg_catalog", {}, []).error == "files"


def test_K01_02_multiple_layers_and_zip_preserve_binary_identity():
    doc = package("""
    CREATE TABLE extra (fid INTEGER PRIMARY KEY, geom POINT);
    INSERT INTO gpkg_contents(table_name,data_type,srs_id) VALUES ('extra','features',4547);
    INSERT INTO gpkg_geometry_columns VALUES('extra','geom','POINT',4547,0,0);
    """)
    raw = base64.b64decode(doc.content)
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("现场/地块.gpkg", raw)
    archive = File(name="矢量.zip", content=base64.b64encode(buf.getvalue()).decode())
    result = execute("data.gpkg_catalog", {}, [archive]).result["catalog"]
    assert result["sha256"] == hashlib.sha256(raw).hexdigest()
    assert [entry["name"] for entry in result["layers"]] == ["extra", "uncovered"]
    assert result["candidates"] == 1 and result["layers"][0]["issues"]
    assert not result["layers"][1]["issues"]


def test_K02_02_modified_gdal_wkt_is_not_a_registry_match():
    doc = package(
        "UPDATE gpkg_spatial_ref_sys SET definition=replace(definition,'500000','500001') WHERE srs_id=4547"
    )
    assert not execute("data.gpkg_catalog", {}, [doc]).result["catalog"]["candidates"]


def test_K03_06_K18_04_catalog_cli_and_chat(tmp_path):
    item = package()
    path = tmp_path / "地块 数据.GPKG"
    data = base64.b64decode(item.content)
    path.write_bytes(data)
    args = ("data.gpkg_catalog", "--input", str(path), "--params", json.dumps({"source": 4547}))
    assert invoke(*args, "--dry-run")[0] == 0
    status, result = invoke(*args)
    assert status == 0 and result["results"][0]["result"]["catalog"]["candidates"] == 1
    assert path.read_bytes() == data
    svc = Service(Project(tmp_path / "目录.smartapp"))
    for text in ("查看图层", "检查数据", "有哪些图层"):
        k = svc.db.create()
        out = run(svc, k, text, [item])
        assert out["pending"] and not out["current"]
        assert "1 个矢量图层" in out["entries"][-1]["answer"]
        assert "parcel_id" in str(out["entries"][-1]["notices"])
        assert "001" not in str(out["entries"][-1]["notices"])
