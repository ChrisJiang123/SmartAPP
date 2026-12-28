import pytest
from pyproj import CRS, Transformer
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_gis import layer
from test_service import ready

Q = {"meridian": 114, "prefix": False, "title": "测试"}


def points(epsg=4490):
    return [layer("测点", "Point", [[114, 30], [114.05, 30.08]], epsg)]


def test_K02_03_all_registered_bands():
    for epsg in range(4513, 4555):
        crs = CRS.from_epsg(epsg)
        west, south, east, north = crs.area_of_use.bounds
        lon, lat = (west + east) / 2, (south + north) / 2
        central = next(p.value for p in crs.coordinate_operation.params if "longitude" in p.name.lower())
        q = Q | {"prefix": epsg < 4534, "meridian": int(central)}
        result = execute("crs.project", q, [layer("点", "Point", [[lon, lat]], 4490)]).result
        assert result["crs"] == epsg
        e, n = Transformer.from_crs(4490, epsg, always_xy=True).transform(lon, lat)
        row = result["rows"][0]
        assert abs(row["east"] - e) < 0.0001 and abs(row["north"] - n) < 0.0001
        assert result["roundtripMm"] < 0.1
        inputs = [layer("点", "Point", [[e, n]], epsg)]
        geo = execute("crs.geographic", {"title": "经纬度"}, inputs).result
        back = geo["rows"][0]
        delta = CRS.from_epsg(4490).get_geod().inv(lon, lat, back["east"], back["north"])[2]
        assert delta * 1000 < 0.1 and geo["roundtripMm"] < 0.1
        assert execute("crs.suggest", {}, inputs).result["meridian"] == central


def test_K02_03_planar_precision():
    assert describe("crs.project")["inputs"] == ["points"]
    raw = points()
    text = raw[0].content
    result = execute("crs.project", Q, raw).result
    assert result["crs"] == 4547 and result["sourceCrs"] == 4490
    assert result["roundtripMm"] < 0.1
    assert result["rows"][0]["east"] == pytest.approx(500000, rel=0, abs=0.0001)
    assert result["rows"][0]["north"] == pytest.approx(3320113.397845, rel=0, abs=0.0001)
    e, n = Transformer.from_crs(4490, 4547, always_xy=True).transform(114.05, 30.08)
    assert abs(result["rows"][1]["east"] - e) < 0.0001
    assert abs(result["rows"][1]["north"] - n) < 0.0001
    assert raw[0].content == text
    source = layer("点", "Point", [[e, n]], 4547)
    other = execute("crs.project", Q | {"prefix": True}, [source]).result
    assert other["crs"] == 4526 and abs(other["rows"][0]["east"] - e - 38000000) < 0.0001
    assert other["roundtripMm"] < 0.1


@pytest.mark.parametrize(
    "code,p",
    [
        (4490, [30, 114]),
        (4490, [114, 100]),
        (4490, [117, 30]),
        (4526, [37500000, 3300000]),
        (4547, [38500000, 3300000]),
        (4326, [114, 30]),
        (999999, [114, 30]),
        (4490, [114, 30, 10]),
        (4490, [114, -30]),
        (4490, [114, float("nan")]),
        (4547, [114, 30]),
        (4526, [500000, 3300000]),
    ],
)
def test_K02_02_bad_band_axes_or_datum(code, p):
    resp = execute("crs.project", Q, [layer("点", "Point", [p], code)])
    assert resp.error and not resp.result and resp.outcome == "projectUnchanged"


@pytest.mark.parametrize(
    "change", [{"meridian": 115}, {"meridian": 180}, {"prefix": 1}, {"meridian": "114"}, {"accuracy": 0}]
)
def test_K03_02_unsupported_projection(change):
    assert execute("crs.project", Q | change, []).error == "params"


@pytest.mark.parametrize(
    "sentence",
    [
        "这批坐标转成 2000 三度带 114 度",
        "测点转为CGCS2000三度带中央经线114°",
        "坐标转换到国家2000坐标系3度带114度",
    ],
)
def test_K02_01_K18_04_say_projection(sentence, tmp_path):
    svc = Service(Project(tmp_path / "点.smartapp"))
    key = svc.db.create()
    svc.submit(key, sentence, points())
    state = ready(svc, key)
    assert state["current"]["crs"] == 4547 and "往返" in state["entries"][-1]["answer"]
    svc.submit(key, "加带号", [])
    out = ready(svc, key)
    assert out["current"]["crs"] == 4526 and out["before"] is None
    svc.submit(key, "把图名改为测点", [])
    assert ready(svc, key)["current"]["query"]["title"] == "测点"
    svc.submit(key, "撤销", [])
    assert ready(svc, key)["current"] == out["current"]
    assert svc.db.lineage(key, 2)[1]["command"] == "crs.project"


def test_K03_06_projection_cli(tmp_path):
    import json

    from test_cli import invoke

    file = tmp_path / "坐标 曲线.geojson"
    file.write_text(points()[0].content, encoding="utf8")
    code, report = invoke("crs.project", "--params", json.dumps(Q), "--input", str(file))
    assert code == 0 and report["results"][0]["result"]["crs"] == 4547


def test_K02_02_missing_or_duplicate_ids():
    import json

    file = points()[0]
    obj = json.loads(file.content)
    del obj["crs"]
    file.content = json.dumps(obj)
    assert execute("crs.project", Q, [file]).error == "datum"
    file = points()[0]
    obj = json.loads(file.content)
    obj["features"][1]["id"] = obj["features"][0]["id"]
    file.content = json.dumps(obj)
    assert execute("crs.project", Q, [file]).error == "point_id"
