"""Open the same declared Mercator layers in the point, parcel and container readers."""

import base64
import json

import pytest
from pyproj import CRS
from sa_agent.work import Service
from sa_data.uncovered import layer as encode_layer
from sa_spec.models import File
from sa_tools.project import Project
from sa_tools.registry import execute
from shapely.geometry import MultiPolygon, box
from test_cli import invoke
from test_csv_points import table
from test_gis import Q, layer
from test_lineage import run
from test_shp import point

ROW = "点号,东坐标,北坐标\n001,500000,3300000"


def shape_files(code):
    files = point(cpg="936")
    prj = next(item for item in files if item.name.endswith(".prj"))
    prj.content = base64.b64encode(CRS.from_epsg(code).to_wkt().encode()).decode()
    return files


def parcel_file(code):
    area = MultiPolygon([box(500000, 3300000, 500100, 3300100)])
    return File(
        name="待核地块.gpkg",
        content=encode_layer(code, [("001", area)]),
        gpkg_layer="uncovered",
        gpkg_id="parcel_id",
    )


def batch(code, kind):
    if kind == "shape":
        return shape_files(code) + [parcel_file(code)]
    if kind == "csv":
        return [table(f"点号,东坐标,北坐标,EPSG\n001,500000,3300000,{code}"), parcel_file(code)]
    return [table(ROW, source_epsg=code), parcel_file(code)]


@pytest.mark.parametrize("code", [3395, 3832])
@pytest.mark.parametrize("kind", ["csv", "shape", "declared"])
def test_K01_02_K18_03_round_trip_vector_sources(tmp_path, code, kind):
    files = batch(code, kind)
    original = [item.content for item in files]
    check = execute("data.gpkg_catalog", {}, [files[-1]])
    assert check.result["catalog"]["candidates"] == 1
    assert check.result["catalog"]["layers"][0]["epsg"] == code
    assert not execute("data.check", {}, files[:-1]).result["issues"]
    path = tmp_path / "不同文件.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    text = f"源 EPSG:{code}，计算投影 EPSG:{code}，水源周边200米缓冲区"
    result = run(app, key, text, files)["current"]
    assert result["sourceCrs"] == result["crs"] == code
    assert result["count"] == 1 and result["covered"] == pytest.approx(10000)
    assert result["rows"][0]["id"] == "001" and "投影变形" in "".join(result["notices"])
    new = run(Service(Project(path)), key, "改成 50 米")["current"]
    assert new["version"] == 2 and 0 < new["covered"] < result["covered"]
    assert new["crs"] == code and [item.content for item in files] == original
    incompatible = Q | {"source": 3857, "epsg": code}
    if kind == "csv":
        # A conflicting code in a row is caught before the cross-layer check.
        row = execute("gis.buffer", incompatible, files)
        assert row.error == "csv_rows" and not row.result
        assert len(row.notices) == 1 and all(
            v in row.notices[0] for v in ("第 2 行", "第 4 列", "EPSG:3857", "冲突")
        )
        files[0] = files[0].model_copy(update={"source_epsg": code})
    mismatch = execute("gis.buffer", incompatible, files)
    assert mismatch.error == "source_conflict" and not mismatch.result


@pytest.mark.parametrize("code", [3395, 3832])
def test_K03_06_K18_04_point_file_cli(tmp_path, code):
    source = tmp_path / "水源.csv"
    source.write_text(ROW, encoding="utf-8-sig")
    ring = [
        [[500000, 3300000], [500100, 3300000], [500100, 3300100], [500000, 3300100], [500000, 3300000]]
    ]
    polygon = tmp_path / "地块.geojson"
    polygon.write_text(layer("地块", "Polygon", [ring], code).content, encoding="utf8")
    status, response = invoke(
        "gis.buffer",
        "--input",
        str(source),
        str(polygon),
        "--params",
        json.dumps(Q | {"source": code, "epsg": code}),
        "--source-epsg",
        str(code),
    )
    assert status == 0 and response["results"][0]["result"]["covered"] == pytest.approx(10000)
