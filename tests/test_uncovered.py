import base64
import sqlite3
from contextlib import closing

import pytest
import shapely as sh
from fastapi.testclient import TestClient
from sa_agent.intent import parse
from sa_server.api import create_app
from sa_tools.registry import execute
from test_csv_points import table
from test_gis import Q, box, layer
from test_service import ready


def dataset():
    return [
        layer("地块", "Polygon", [box(500000)]),
        layer("河流", "LineString", [[[500050, 3299900], [500050, 3300200]]]),
    ]


def inspect(content):
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(content)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT geometry_type_name,srs_id FROM gpkg_geometry_columns").fetchone() == (
            "MULTIPOLYGON",
            4547,
        )
        rows = db.execute("SELECT parcel_id,geom,area_m2 FROM uncovered").fetchall()
        for _, blob, area in rows:
            assert blob[:4] == b"GP\x00\x03" and int.from_bytes(blob[4:8], "little") == 4547
            assert sh.from_wkb(blob[40:]).area == pytest.approx(area)
        return rows


@pytest.mark.parametrize("radius,area,pieces", [(10, 8000, 2), (50, 0, 0), (60, 0, 0)])
def test_K18_03_GIS_uncovered_multipart_and_empty(radius, area, pieces):
    q = Q | {"export_uncovered": True, "radius": radius}
    result = execute("gis.buffer", q, dataset()).result
    assert result["remaining"] == pytest.approx(area)
    rows = inspect(base64.b64decode(result["geopackage"]))
    assert len(rows) == result["uncoveredCount"] == int(bool(pieces))
    if rows:
        key, blob, actual = rows[0]
        assert key == "0" and actual == pytest.approx(area)
        assert len(sh.from_wkb(blob[40:]).geoms) == pieces
    assert execute("gis.buffer", q, dataset()).result == result


def test_K07_03_compound_csv_and_hole():
    plan = parse(
        "用 CSV 点表和地块做叠加，源 EPSG:4547，计算投影 EPSG:4547，缓冲半径10米，输出未覆盖面图层",
        None,
        True,
    )
    assert plan.query["sites_format"] == "csv" and plan.query["export_uncovered"]
    assert execute("gis.buffer", plan.query, dataset()).error == "sites_format"
    csv = table("id,E,N\n001,500050,3300050")
    out = execute("gis.buffer", plan.query, [dataset()[0], csv]).result
    data = inspect(base64.b64decode(out["geopackage"]))
    geometry = sh.from_wkb(data[0][1][40:])
    assert len(geometry.geoms[0].interiors) == 1
    assert geometry.area + out["covered"] == pytest.approx(10000)


def test_K03_04_K01_05_export_after_edit_and_scope(tmp_path):
    api = create_app(tmp_path, "http://testserver", "local-test")
    svc = api.state.service
    k = svc.db.create()
    svc.submit(k, "半径10米缓冲区", dataset())
    assert ready(svc, k)["current"]["version"] == 1
    svc.submit(k, "导出未覆盖面", [])
    result = ready(svc, k)["current"]
    assert result["version"] == 2 and "geopackage" not in result and result["gpkgId"]
    svc.submit(k, "改成15米", [])
    third = ready(svc, k)["current"]
    assert third["remaining"] == pytest.approx(7000)
    assert third["gpkgId"] != result["gpkgId"]
    auth = {"authorization": "Bearer local-test"}
    url = f"/api/chats/{k}/version/2/uncovered"
    with TestClient(api) as client:
        assert client.get(url).status_code == 403
        assert client.get(url.replace(k, svc.db.create()), headers=auth).status_code == 404
        assert client.get(url.replace("/2/", "/1/"), headers=auth).status_code == 404
        assert inspect(client.get(url, headers=auth).content)[0][-1] == pytest.approx(8000)
        with closing(svc.db.connect()) as db, db:
            db.execute(
                "UPDATE vector_exports SET content=? WHERE sha256=?", (b"tampered", result["gpkgId"])
            )
        assert client.get(url, headers=auth).status_code == 409
