"""Coverage and remaining polygons are separate versioned exports of the same split."""

import base64
import json
import sqlite3
from contextlib import closing

import pytest
import shapely as sh
from fastapi.testclient import TestClient
from sa_agent.intent import parse
from sa_server.api import create_app
from sa_tools.registry import execute
from test_cli import invoke
from test_gis import Q, layer
from test_lineage import run
from test_uncovered import dataset, inspect


def covered(raw):
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(raw)
        assert db.execute("SELECT table_name,srs_id FROM gpkg_contents").fetchall() == [
            ("coverage", 4547)
        ]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        return db.execute("SELECT parcel_id,area_m2,geom FROM coverage ORDER BY fid").fetchall()


@pytest.mark.parametrize("radius,area", [(10, 2000), (50, 10000), (60, 10000)])
def test_K18_03_same_geometry_as_map_and_complement_of_remaining(radius, area):
    query = Q | {"radius": radius}
    result = execute("gis.buffer", query | {"export_coverage": True}, dataset()).result
    assert result["coverageCount"] == result["count"] == 1
    assert "uncoveredCount" not in result
    ((name, measured, geom),) = covered(base64.b64decode(result["geopackage"]))
    assert name == "0" and area == measured == result["covered"]
    shape = sh.from_wkb(geom[40:])
    assert shape.equals(sh.from_geojson(json.dumps(result["parcels"][0]["coverage"])))
    other = execute("gis.buffer", query | {"export_uncovered": True}, dataset()).result
    remaining = inspect(base64.b64decode(other["geopackage"]))
    if remaining:
        rest = sh.from_wkb(remaining[0][1][40:])
        assert shape.intersection(rest).area == 0 and shape.union(rest).area == 10000
    assert result["rows"] == other["rows"]


def test_K18_03_tangency_is_an_empty_coverage_layer():
    point = layer("点", "Point", [[499990, 3300050]])
    query = Q | {"radius": 10, "export_coverage": True}
    reply = execute("gis.buffer", query, [dataset()[0], point])
    assert not reply.error and reply.result["coverageCount"] == 0
    assert not covered(base64.b64decode(reply.result["geopackage"]))
    assert any("覆盖图层为空" in note for note in reply.notices)
    assert execute("gis.buffer", query | {"export_uncovered": True}, dataset()).error == "params"


@pytest.mark.parametrize("phrase", ["导出覆盖面", "输出地块覆盖区域", "导出已覆盖面图层"])
def test_K07_03_coverage_original_request_and_context(phrase):
    original = parse("半径10米缓冲区，" + phrase, None, True)
    assert original.action == "buffer" and original.query["export_coverage"]
    repeat = parse(phrase, Q | {"export_uncovered": True}, False)
    assert repeat.query["export_coverage"] and not repeat.query.get("export_uncovered")


def test_K03_06_coverage_cli_export(tmp_path):
    paths = []
    for f in dataset():
        p = tmp_path / f.name
        p.write_text(f.content, encoding="utf8")
        paths.append(str(p))
    query = Q | {"radius": 10, "export_coverage": True}
    code, output = invoke("gis.buffer", "--input", *paths, "--params", json.dumps(query))
    assert code == 0
    assert covered(base64.b64decode(output["results"][0]["result"]["geopackage"]))[0][1] == 2000


def test_K01_05_coverage_scoped_by_kind_chat_and_version(tmp_path):
    api = create_app(tmp_path, "http://testserver", "local-test")
    s = api.state.service
    k = s.db.create()
    run(s, k, "半径10米缓冲区", dataset())
    remaining = run(s, k, "导出未覆盖面")["current"]
    assert remaining["version"] == 2 and remaining["uncoveredCount"] == 1
    record = run(s, k, "导出覆盖面")["current"]
    assert record["origins"]["export_coverage"]["quote"] == "导出覆盖面"
    assert record["version"] == 3 and record["coverageCount"] == 1 and "uncoveredCount" not in record
    assert record["gpkgId"] != remaining["gpkgId"]
    revised = run(s, k, "改成15米")["current"]
    assert revised["query"]["export_coverage"] and revised["covered"] == 3000
    assert run(s, k, "撤销")["current"] == record
    assert run(s, k, "撤销")["current"] == remaining
    assert run(s, k, "核对本次对话")["entries"][-1]["audit"]["vectors"] == 3
    url = f"/api/chats/{k}/version/3/coverage"
    auth = {"authorization": "Bearer local-test"}
    with TestClient(api) as client:
        assert client.get(url).status_code == 403
        assert client.get(url.replace(k, s.db.create()), headers=auth).status_code == 404
        assert client.get(url.replace("/3/", "/2/"), headers=auth).status_code == 404
        assert client.get(url.replace("coverage", "uncovered"), headers=auth).status_code == 404
        response = client.get(url, headers=auth)
        assert "coverage.gpkg" in response.headers["content-disposition"]
        assert covered(response.content)[0][1] == 2000
        assert covered(client.get(url.replace("/3/", "/4/"), headers=auth).content)[0][1] == 3000
