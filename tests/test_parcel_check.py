"""A separate read-only feature check follows a directory-only overview."""

import base64
import re

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_geopackage import package
from test_gis import files
from test_gpkg_parcels import invalid_fields, multiple
from test_lineage import run
from test_zonal_shp import shp


def selected(sql=""):
    src = package(sql)
    src.gpkg_layer = "uncovered"
    src.gpkg_id = "parcel_id"
    return src


def test_K01_02_K03_06_parcel_check_and_cli(tmp_path):
    doc = selected()
    raw = base64.b64decode(doc.content)
    report = execute("data.parcel_check", {}, [doc])
    assert not describe("data.parcel_check")["modifies"]
    assert report.outcome == "unchanged" and not report.error and not report.result["issues"]
    info = report.result["layers"][0]
    assert info["count"] == 2 and info["crs"] == 4547
    assert info["bounds"] == [500000, 3300000, 500300, 3300100]
    assert "2 个地块" in report.result["summary"] and "EPSG:4547" in report.result["summary"]
    assert any("parcel_id" in note for note in report.notices)
    # The numeric northing 3300100 includes these digits. Look for actual IDs.
    assert not re.search(r"(?<!\d)00[12](?!\d)", str(report))
    path = tmp_path / doc.name
    path.write_bytes(raw)
    status, result = invoke(
        "data.parcel_check",
        "--params",
        "{}",
        "--input",
        str(path),
        "--gpkg-layer",
        "uncovered",
        "--gpkg-id",
        "parcel_id",
    )
    assert status == 0 and result["results"][0]["result"] == report.result
    assert path.read_bytes() == raw


def test_K01_03_directory_and_features_are_separate():
    data = selected("UPDATE uncovered SET geom=x'01' WHERE fid=2")
    summary = execute("data.summary", {}, [data]).result
    assert not summary["issues"]
    assert "未读取要素" in summary["summary"] and "登记范围" in summary["summary"]
    assert "EPSG:4547" in summary["summary"] and "500300" in summary["summary"]
    report = execute("data.parcel_check", {}, [data])
    assert report.error == "gpkg_input" and not report.result
    assert "第 2 行" in report.notices[0]
    other = selected("UPDATE uncovered SET geom=(SELECT geom FROM uncovered WHERE fid=1) WHERE fid=2")
    assert execute("data.parcel_check", {}, [other]).error == "overlap"
    assert execute("data.parcel_check", {}, [files()[0]]).error == "parcel_input"
    assert execute("data.parcel_check", {}, files()).error == "parcel_input"
    for source, count in [([files()[1]], 3), (shp(), 2)]:
        info = execute("data.parcel_check", {}, source).result
        assert info["layers"][0]["count"] == count


@pytest.mark.parametrize("words", ["检查地块", "核对地块边界", "这些地块有没有重叠"])
def test_K01_03_K07_03_no_result_version_for_feature_review(tmp_path, words):
    path = tmp_path / "核对.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    lookup = run(app, key, "查看图层", [multiple()])
    assert "未读取要素" in lookup["entries"][-1]["answer"]
    assert run(app, key, words)["entries"][-1]["choiceKind"] == "gpkg_layer"
    run(app, key, "田块")
    app = Service(Project(path))
    ready = run(app, key, "宗地号")
    assert ready["current"] is None and ready["pending"]
    assert "2 个地块" in ready["entries"][-1]["answer"]
    assert "田块" in str(ready["entries"][-1]["notices"])
    assert "地-001" not in str(ready)


def test_K07_03_invalid_column_recoverable_in_review(tmp_path):
    app = Service(Project(tmp_path / "多选.smartapp"))
    k = app.db.create()
    prior = run(app, k, "用示例数据试试")["current"]
    run(app, k, "检查地块", [invalid_fields()])
    bad = run(app, k, "乡镇")
    assert "乡镇" not in bad["entries"][-1]["choiceValues"] and bad["current"] == prior
    repaired = run(app, k, "parcel_id")
    assert repaired["current"] == prior and "2 个地块" in repaired["entries"][-1]["answer"]
