"""Export archived NDVI statistics alongside the exact original result TIFF."""

import base64
import csv
import hashlib
import io
import sqlite3
import zipfile

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_lineage import run
from test_ndvi import scene


def check_archive(data, source, result):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert sorted(z.namelist()) == ["ndvi.csv", "ndvi.tif"]
        assert z.read("ndvi.tif") == source
        rows = list(csv.DictReader(io.StringIO(z.read("ndvi.csv").decode("utf-8-sig"))))
    assert len(rows) == 1
    row = rows[0]
    assert list(row) == [
        "red_band",
        "nir_band",
        "total",
        "valid",
        "nodata",
        "min",
        "max",
        "mean",
        "outside_range",
        "red_only",
        "nir_only",
        "both",
        "zero_denominator",
        "unstable_denominator",
    ]
    assert int(row["total"]) == result["width"] * result["height"]
    assert int(row["valid"]) + int(row["nodata"]) == int(row["total"])
    assert sum(int(row[k]) for k in list(row)[-5:]) == int(row["nodata"])
    for key in ("min", "max", "mean"):
        assert float(row[key]) == result["stats"][key]
    return row


@pytest.mark.parametrize("words", ["打包植被指数", "导出NDVI成果包", "下载第1版的植被指数统计包"])
def test_K18_03_RS_D04_one_grid_and_statistics_file(tmp_path, words):
    api = create_app(tmp_path, "http://testserver", "unit")
    s = api.state.service
    k = s.db.create()
    f = scene(red=[[1, -99, 3], [-99, 1, 1]], nir=[[3, 5, -99], [-99, -1, -2]])
    current = run(s, k, "算一下植被指数", [f])["current"]
    assert current and current["stats"]["valid"] == 2
    before = s.db.raster(k, 1)
    state = run(s, k, words)
    assert state["current"] == current
    digest = state["entries"][-1]["ndviBundle"]["sha256"]
    auth = {"authorization": "Bearer unit"}
    url = f"/api/chats/{k}/version/1/ndvi?sha256={digest}"
    with TestClient(api) as c:
        assert c.get(url).status_code == 403
        assert c.get(url.replace(digest, "1" * 64), headers=auth).status_code == 409
        r = c.get(url, headers=auth)
        assert r.headers["content-type"] == "application/zip"
    assert hashlib.sha256(r.content).hexdigest() == digest
    row = check_archive(r.content, before, current)
    assert [int(row[k]) for k in list(row)[-6:]] == [1, 1, 1, 1, 1, 0]
    assert [row["red_band"], row["nir_band"]] == ["2", "1"]
    again = execute("rs.ndvi_archive", {}, [], workspace=ProjectRef(s.db.path, k))
    assert base64.b64decode(again.result["archive"]) == r.content
    assert s.db.raster(k, 1) == before


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE inputs SET files='[]'",
        "UPDATE versions SET result=json_set(result,'$.stats.mean',-3)",
        "UPDATE rasters SET content=x'00'",
        "UPDATE versions SET result=json_set(result,'$.validity.rows[0].pixels',1)",
    ],
)
def test_K01_05_RS_D04_refuse_broken_layer_or_stats(tmp_path, sql):
    s = create_app(tmp_path, "http://testserver", "unit").state.service
    k = s.db.create()
    result = run(s, k, "求NDVI", [scene()])["current"]
    assert result and result["rasterId"]
    with sqlite3.connect(s.db.path) as db:
        db.execute(sql)
    report = execute("rs.ndvi_archive", {}, [], workspace=ProjectRef(s.db.path, k))
    assert report.error == "integrity" and not report.result
