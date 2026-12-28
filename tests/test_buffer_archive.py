"""Legacy coverage, optional remaining faces and plain metric balance by parcel."""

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
from test_coverage_export import covered
from test_lineage import run
from test_uncovered import dataset, inspect


def read_split(content, remaining):
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        assert sorted(z.namelist()) == ["coverage.gpkg", "parcels.csv"] + (
            ["uncovered.gpkg"] if remaining else []
        )
        tables = list(csv.DictReader(io.StringIO(z.read("parcels.csv").decode("utf-8-sig"))))
        if remaining:
            missing = inspect(z.read("uncovered.gpkg"))
            assert len(missing) == 1 and missing[0][-1] == 8000
        assert covered(z.read("coverage.gpkg"))[0][1] == 2000
    assert tables == [
        {
            "parcel_id": "0",
            "area_m2": "10000.0",
            "covered_m2": "2000.0",
            "percent": "20.0",
            "uncovered_m2": "8000.0",
        }
    ]


@pytest.mark.parametrize("words", ["打包缓冲区结果", "导出地块覆盖包", "下载第1版的缓冲区成果包"])
def test_K18_03_K03_05_buffer_archive_without_changing_map(tmp_path, words):
    api = create_app(tmp_path, "http://testserver", "unit")
    s = api.state.service
    k = s.db.create()
    first = run(s, k, "半径10米缓冲区", dataset())["current"]
    assert first["covered"] == 2000
    state = run(s, k, words)
    assert state["current"] == first
    info = state["entries"][-1]["bufferBundle"]
    assert info["version"] == 1 and info["parcels"] == 1 and not info["uncovered"]
    auth = {"authorization": "Bearer unit"}
    path = f"/api/chats/{k}/version/1/buffer"
    with TestClient(api) as c:
        assert c.get(path, params={"sha256": info["sha256"]}).status_code == 403
        r = c.get(path, headers=auth, params={"sha256": info["sha256"]})
        assert r.status_code == 200 and hashlib.sha256(r.content).hexdigest() == info["sha256"]
        read_split(r.content, False)
    assert run(s, k, "撤销")["current"] is None
    assert run(s, k, "重做")["current"] == first


def test_K01_05_selected_archive_after_unit_change_and_undo(tmp_path):
    s = create_app(tmp_path, "http://testserver", "unit").state.service
    k = s.db.create()
    run(s, k, "半径10米缓冲区", dataset())
    second = run(s, k, "导出未覆盖面")["current"]
    third = run(s, k, "面积改成公顷")["current"]
    assert third["displayUnit"] == "公顷" and third["version"] == 3
    assert run(s, k, "撤销")["current"] == second
    reply = execute("gis.buffer_archive", {"version": 3}, [], workspace=ProjectRef(s.db.path, k))
    assert reply.outcome == "unchanged" and reply.result["uncovered"]
    read_split(base64.b64decode(reply.result["archive"]), True)
    assert run(s, k, "重做")["current"] == third
    run(s, k, "导出覆盖面")
    fresh = execute("gis.buffer_archive", {}, [], workspace=ProjectRef(s.db.path, k))
    read_split(base64.b64decode(fresh.result["archive"]), False)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE inputs SET files='[]'",
        "UPDATE versions SET result=json_set(result,'$.rows[0].covered',0.0)",
        "UPDATE versions SET result=json_set(result,'$.outside',9)",
        "UPDATE vector_exports SET content=x'00'",
    ],
)
def test_K01_05_refuse_tampered_area_or_export(tmp_path, sql):
    s = create_app(tmp_path, "http://testserver", "unit").state.service
    k = s.db.create()
    run(s, k, "半径10米缓冲区", dataset())
    assert run(s, k, "导出覆盖面")["current"]["gpkgId"]
    with sqlite3.connect(s.db.path) as db:
        db.execute(sql)
    report = execute("gis.buffer_archive", {}, [], workspace=ProjectRef(s.db.path, k))
    assert report.error == "integrity" and not report.result
