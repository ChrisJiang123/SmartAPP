import base64
import hashlib
import json
from pathlib import Path

import pytest
from sa_agent.work import Service
from sa_spec.models import File
from sa_tools.project import Project
from sa_tools.registry import execute
from test_cli import invoke
from test_gis import Q, files
from test_projection import Q as PROJECT
from test_service import ready


def table(text, encoding="utf-8-sig", **fields):
    return File(name="水源点.csv", content=base64.b64encode(text.encode(encoding)).decode(), **fields)


@pytest.mark.parametrize("codec", ["utf-8-sig", "gb18030"])
def test_K18_03_K01_03_inspect_valid_csv_before_projecting(codec):
    source = '附记,北坐标,点号,东坐标,EPSG\n"居民区,取水",3300000,001,500000,4547\n备选,3300001,002,500001,4547'
    item = table(source, encoding=codec, codec=codec if codec == "gb18030" else None)
    report = execute("data.check", {}, [item])
    assert report.outcome == "unchanged" and not report.error and not report.choice
    (layer,) = report.result["layers"]
    assert layer["crs"] == 4547 and layer["count"] == 2 and not layer["issues"]
    assert layer["bounds"] == [500000, 3300000, 500001, 3300001]
    assert layer["attributes"]["columns"] == 5
    assert any(codec.upper() in line and "东坐标、北坐标" in line for line in report.notices)
    assert "居民区" not in str(report)
    assert base64.b64decode(item.content) == source.encode(codec)


def test_K01_02_K01_04_csv_round_trip(tmp_path):
    source = '点号,北坐标 N（米）,东坐标 E（米）,源坐标系,目标坐标系,备注\r\n001,3320113.397845,500000,EPSG:4490,EPSG:4547,"东区,取水口"\r\n'
    f = table(source)
    svc = Service(Project(tmp_path / "导入.smartapp"))
    k = svc.db.create()
    svc.submit(k, "转成经纬度", [f])
    result = ready(svc, k)["current"]
    assert result["sourceCrs"] == 4547
    assert result["rows"][0]["id"] == "001"
    assert abs(result["rows"][0]["east"] - 114) < 1e-9
    assert result["rows"][0]["north"] == pytest.approx(30, rel=0, abs=1e-9)
    assert (
        svc.db.lineage(k, 1)[0]["sources"][0]["sha256"]
        == hashlib.sha256(source.encode("utf-8-sig")).hexdigest()
    )
    assert svc.db.files(result["dataset"])[0] == [f]


@pytest.mark.parametrize("codec", ["utf-8-sig", "gbk", "gb18030"])
def test_K01_03_csv_encoding(codec):
    f = table("点号,经度,纬度,EPSG\n点01,114,30,4490", codec)
    r = execute("crs.project", PROJECT, [f])
    assert not r.error and r.result["rows"][0]["id"] == "点01"
    assert r.result["rows"][0]["east"] == pytest.approx(500000)


def test_K07_03_axis_then_epsg(tmp_path):
    folder = tmp_path / "回复.smartapp"
    svc = Service(Project(folder))
    key = svc.db.create()
    svc.submit(key, "转成经纬度", [table("id,x,y\n012,3320113.397845,500000")])
    state = ready(svc, key)
    assert state["current"] is None and state["pending"]
    svc.submit(key, next(x for x in state["entries"][-1]["options"] if x.startswith("X 是北")), [])
    second = ready(svc, key)
    assert second["pending"] and "EPSG" in second["entries"][-1]["answer"]
    svc = Service(Project(folder))
    for value in ["EPSG:999999", "EPSG:12345", "EPSG:4526", "你定"]:
        svc.submit(key, value, [])
        retry = ready(svc, key)
        assert retry["pending"] and retry["entries"][-1]["choiceKind"] == "source_epsg"
    svc.submit(key, "EPSG:4547", [])
    third = ready(svc, key)["current"]
    assert third["rows"][0]["id"] == "012"
    assert third["rows"][0]["east"] == pytest.approx(114)
    saved = svc.db.lineage(key, 1)[0]["sources"][0]
    assert saved["source_epsg"] == 4547 and saved["xy_order"] == "NE"


def test_K01_03_choices_are_unambiguous():
    source = table("id,x,y\nP,500000,3320113")
    other = source.model_copy(update={"name": source.name.upper()})
    assert execute("data.check", {}, [source, other]).error == "duplicate_file"


def test_K01_03_csv_reject_partial():
    r = execute(
        "data.check",
        {},
        [
            table(
                "id,E,N,EPSG\n001,500000,3320000,4547\n001,500000,3320000,4547\n003,bad,3320000,4547\n004,0,0,4548"
            )
        ],
    )
    assert r.error and not r.result and r.outcome == "projectUnchanged"
    assert all(any(f"第 {i} 行" in n for n in r.notices) for i in (3, 4, 5))


@pytest.mark.parametrize(
    "content",
    [
        "id,E,E,EPSG\na,1,2,4547",
        "id,lon,lat,EPSG\na,114,30,4547",
        "id,E,N,EPSG\na,1,inf,4547",
        "id,E,N,EPSG\na,1,2,999999",
        "id,E,N,EPSG\n,500000,3320000,4547",
        "id,E,N,EPSG\nA,500000,3320000,4547,extra",
    ],
)
def test_K01_03_invalid_csv(content):
    r = execute("crs.geographic", {"title": "经纬度"}, [table(content)])
    assert r.error in {"csv_header", "csv_rows", "csv_units"} and not r.result


def test_K01_03_ambiguous_codec_then_buffer(tmp_path):
    svc = Service(Project(tmp_path / "缓冲区.smartapp"))
    key = svc.db.create()
    f = table("id,E,N\n取水,500000,3300000", "utf-8")
    svc.submit(key, "缓冲区分析", [f, files()[1]])
    assert ready(svc, key)["pending"]
    svc.submit(key, "800米", [])
    entry = ready(svc, key)["entries"][-1]
    assert entry["choiceKind"] == "codec"
    svc.submit(key, "UTF-8", [])
    assert ready(svc, key)["entries"][-1]["choiceKind"] == "source_epsg"
    svc.submit(key, "4547", [])
    result = ready(svc, key)["current"]
    assert result["analysis"] == "buffer" and result["count"] == 2


def test_K01_03_no_partial_import_in_chat(tmp_path):
    svc = Service(Project(tmp_path / "检错.smartapp"))
    key = svc.db.create()
    svc.submit(key, "检查数据", [table("id,E,N,EPSG\n" + "001,x,3300000,4547\n" * 10)])
    state = ready(svc, key)
    assert not state["pending"] and state["current"] is None
    diagnostics = state["entries"][-1]["problems"]
    assert len(diagnostics) == 9 and "10" in diagnostics[0] and "第 9 行" in diagnostics[-1]


def test_K03_06_csv_local_replay(tmp_path: Path):
    f = table("id,E,N,EPSG\n水源,500000,3300000,4547")
    assert execute("gis.near", Q, [f, files()[1]]).result["count"] == 1
    p = tmp_path / "坐标表.csv"
    p.write_bytes(b"id,x,y\nP01,500000,3320113.397845")
    code, r = invoke(
        "crs.geographic",
        "--params",
        json.dumps({"title": "test"}),
        "--input",
        str(p),
        "--source-epsg",
        "4547",
        "--xy-order",
        "EN",
    )
    assert code == 0 and r["results"][0]["result"]["rows"][0]["east"] == pytest.approx(114)
