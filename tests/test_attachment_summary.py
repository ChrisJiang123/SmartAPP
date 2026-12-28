import base64

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from sa_spec.models import File
from sa_tools.registry import describe, execute
from test_archive import sample_zip, zipped
from test_cli import invoke
from test_csv_points import table
from test_gis import box, files, layer
from test_ndvi import scene
from test_shp import point
from test_survey import sample


def clean():
    p, q = [500000, 3300000], [500100, 3300100]
    for kind, value in (
        ("Point", p),
        ("MultiPoint", [p, q]),
        ("LineString", [p, q]),
        ("MultiLineString", [[p, q]]),
        ("Polygon", box(500000)),
        ("MultiPolygon", [box(500000), box(500300)]),
    ):
        yield [layer("测区", kind, [value])], [("geojson", 1, 4547)]
    yield [layer("位置", "Point", [[114, 30], [114.2, 30.2]], 4490)], [("geojson", 2, 4490)]
    yield [layer("带号", "Point", [[38500000, 3300000]], 4526)], [("geojson", 1, 4526)]
    bom = layer("西", "Point", [[120, 30]], 4326)
    yield [File(name="点.JSON", content="\ufeff" + bom.content)], [("geojson", 1, 4326)]
    yield files(), [("geojson", 1, 4547), ("geojson", 3, 4547)]
    for encoding in ("utf-8-sig", "gbk", "gb18030"):
        yield [table("点号,经度,纬度,EPSG\n东区,114,30,4490", encoding)], [("csv", 1, 4490)]
    yield [table("id,E,N,EPSG\n01,500000,3300000,4547\n02,500010,3300000,4547")], [("csv", 2, 4547)]
    yield [table("id,x,y\n001,3300000,500000", xy_order="NE", source_epsg=4547)], [("csv", 1, 4547)]
    yield (
        [table("点号,东坐标 E（米）,北坐标 N（米）,目标坐标系\n点,500000,3300000,EPSG:4547")],
        [("csv", 1, 4547)],
    )
    yield [table("id,经度,纬度,EPSG\n012,114,30,4326")], [("csv", 1, 4326)]
    for enc, cpg in (("utf-8", "65001"), ("gbk", "936"), ("gbk", None)):
        yield point(enc, "地块", cpg), [("shp", 1, 4547)]
    yield [*point("utf-8", "水源", "UTF-8"), files()[1]], [("shp", 1, 4547), ("geojson", 3, 4547)]
    for opts in (
        {"planar": "separate"},
        {"planar": "contig"},
        {"labels": ("", "")},
        {"mask": [[True, False], [True, True]]},
    ):
        yield [scene(**opts)], [("tiff", 2, 4547)]
    yield [sample()], [("survey", 8, None)]
    yield [sample(legacy=True).model_copy(update={"xy_order": "EN"})], [("survey", 8, None)]
    yield [sample_zip()], [("geojson", 164, 4547), ("geojson", 1, 4547)]
    yield [zipped({"资料/波段.tif": base64.b64decode(scene().content)})], [("tiff", 2, 4547)]
    yield (
        [zipped({"资料/" + f.name: base64.b64decode(f.content) for f in point("gbk", "地块", "936")})],
        [("shp", 1, 4547)],
    )


def test_K01_02_K01_03_thirty_attachment_variants_are_readonly():
    examples = list(clean())
    assert len(examples) == 30
    assert not describe("data.summary")["modifies"]
    for i, (data, expected) in enumerate(examples, 1):
        original = [f.model_dump() for f in data]
        r = execute("data.summary", {}, data)
        assert r.outcome == "unchanged" and not r.error and not r.result["issues"], (i, r)
        layers = r.result["layers"]
        assert [(v["format"], v["count"], v.get("crs")) for v in layers] == expected, (i, r)
        assert all(len(v["bounds"]) == 4 and "范围" in v["summary"] for v in layers)
        assert all("EPSG:" in v["summary"] for v in layers if v.get("crs"))
        assert [f.model_dump() for f in data] == original


def defects():
    yield point(), "encoding_choice"
    yield point()[:-1], "parts"
    yield [scene(geo=False)], "grid"
    yield [scene(code=3857)], "grid"
    yield [File(name="坏.tif", content="AAAA")], "raster"
    yield [File(name="坏.json", content="{}")], "json"
    yield [File(name="数据.xyz", content="test")], "format_unknown"
    yield [layer("经度", "Point", [[200, 30]], 4490)], "crs"
    yield [layer("地块", "Polygon", [box(500000), box(500010)])], "overlap"
    yield [table("id,x,y\nA,114,30")], "csv_axes"
    yield [table("id,经度,纬度\nA,114,30")], "csv_source"
    yield [table("id,经度,纬度,EPSG\nA,114,30,4490\nA,114,30,4490")], "csv_rows"
    yield [table("id,role,E,N,H,ref_E,ref_N,ref_H\n1,control,1,2,3,1,2,3")], "survey_count"
    yield [table("id,role,E,N,H,ref_E,ref_N,ref_H\n1,control,1,2,3,1,2,bad")], "survey_rows"
    yield [zipped({"../点.csv": b"id,E,N"})], "zip_member"


@pytest.mark.parametrize(("data", "issue"), list(defects()))
def test_K01_03_invalid_attachments_explain_problem(data, issue):
    r = execute("data.summary", {}, data)
    if r.error:
        assert r.error == issue and not r.result
    else:
        assert issue in r.result["issues"] and r.result["summary"]
        assert all(v["summary"] for v in r.result["layers"])


def test_K01_02_attachment_endpoint_never_saves_or_calls_planner(tmp_path):
    app = create_app(tmp_path, "http://testserver", "unit")
    client = TestClient(app)
    endpoint = "/api/attachments/summary"
    headers = {"Authorization": "Bearer unit", "origin": "http://testserver"}
    body = {"files": [f.model_dump() for f in files()]}
    assert client.post(endpoint, json=body).status_code == 403
    assert client.post(endpoint, json={"files": []}, headers=headers).status_code == 422
    assert client.post(endpoint, json=body | {"text": "不应接收"}, headers=headers).status_code == 422
    before = client.get("/api/chats", headers=headers).json()
    result = client.post(endpoint, json=body, headers=headers)
    assert result.status_code == 200 and len(result.json()["layers"]) == 2
    assert client.get("/api/chats", headers=headers).json() == before
    assert "FeatureCollection" not in result.text
    assert result.headers["cache-control"] == "no-store"


def test_K03_06_attachment_summary_cli(tmp_path):
    p = tmp_path / "新建 中文.zip"
    f = sample_zip()
    p.write_bytes(base64.b64decode(f.content))
    status, result = invoke("data.summary", "--input", str(p), "--params", "{}")
    assert status == 0
    assert result["results"][0]["result"] == execute("data.summary", {}, [f]).result
