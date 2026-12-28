import json

import pytest
from pyproj import CRS, Transformer
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_csv_points import table
from test_gis import layer
from test_lineage import run


def points(code=4326, coords=None):
    return [layer("测点", "Point", coords or [[117, 30]], code)]


def test_K02_03_utm_all_registered_zones_and_back():
    for base, lat in ((32600, 30), (32700, -30)):
        for zone in range(1, 61):
            target = base + zone
            central = 6 * zone - 183
            lon = central + 0.245
            src = points(4326, [[central, lat], [lon, lat]])
            original = src[0].content
            result = execute("crs.utm", {"target": target}, src).result
            assert src[0].content == original and result["crs"] == target
            assert result["unit"] == "m" and result["roundtripMm"] <= 0.1
            first, second = result["rows"]
            assert abs(first["east"] - 500000) <= 0.0001
            e, n = Transformer.from_crs(4326, target, always_xy=True).transform(lon, lat)
            assert abs(second["east"] - e) <= 0.0001 and abs(second["north"] - n) <= 0.0001
            back = execute("crs.utm", {"target": 4326}, points(target, [[e, n]])).result
            row = back["rows"][0]
            delta = CRS.from_epsg(4326).get_geod().inv(lon, lat, row["east"], row["north"])[2]
            assert back["unit"] == "degree" and delta * 1000 <= 0.1 and back["roundtripMm"] <= 0.1


@pytest.mark.parametrize("bad", [32600, 32661, 32700, 32761, 4490, 3857, 4547, "32650", True])
def test_K02_02_utm_target_is_typed(bad):
    assert execute("crs.utm", {"target": bad}, points()).error == "params"


@pytest.mark.parametrize(
    ("code", "coords", "target"),
    [
        (4326, [[117, 30], [121, 30]], 32650),
        (4326, [[117, 30]], 32750),
        (4326, [[117, -30]], 32650),
        (4326, [[117, 85]], 32650),
        (4326, [[30, 117]], 32650),
        (4490, [[117, 30]], 32650),
        (3857, [[117, 30]], 32650),
        (4547, [[500000, 3300000]], 4326),
        (32650, [[117, 30]], 4326),
        (32650, [[3300000, 500000]], 4326),
        (32650, [[500000, 3300000]], 32649),
    ],
)
def test_K02_02_utm_reject_wrong_hemisphere_datum_axes_or_outside(code, coords, target):
    r = execute("crs.utm", {"target": target}, points(code, coords))
    assert r.error and not r.result and r.outcome == "projectUnchanged"


def test_K02_02_declared_coordinates_required():
    files = points()
    obj = json.loads(files[0].content)
    del obj["crs"]
    files[0].content = json.dumps(obj)
    assert execute("crs.utm", {"target": 32650}, files).error == "utm_datum"
    assert execute("crs.utm_suggest", {}, files).error == "utm_datum"
    assert execute("crs.web", {"target": 4326}, points(32650, [[500000, 3300000]])).error


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("转成 WGS 84 UTM 50N", 32650),
        ("UTM 01N", 32601),
        ("投影到 UTM 56 南半球", 32756),
        ("UTM 第50带北半球", 32650),
        ("转为 EPSG：３２７５６", 32756),
        ("UTM 反算为 WGS 84 经纬度", 4326),
    ],
)
def test_K02_01_explicit_utm_phrases(text, code):
    intent = parse(text, None, True)
    assert intent.action == "utm" and intent.query["target"] == code


@pytest.mark.parametrize(
    "text", ["UTM 0N", "UTM 61S", "UTM 50N再转成UTM 49N", "EPSG:32650加带号", "UTM 50N EPSG:32750"]
)
def test_K07_03_incompatible_utm(text):
    with pytest.raises(Issue):
        parse(text, None, True)


def test_K07_03_K02_01_utm_question_then_choose_and_revert(tmp_path):
    path = tmp_path / "南半球.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    files = [table("点号,经度,纬度\n01,151.2,-33.9")]
    assert run(app, k, "转为 WGS84 UTM", files)["pending"]
    suggested = run(app, k, "EPSG:4326")
    assert not suggested["current"] and suggested["pending"]
    choices = suggested["entries"][-1]["options"]
    assert choices[0] == "EPSG:32756" and "56S" in suggested["entries"][-1]["answer"]
    app = Service(Project(path))
    assert run(app, k, "UTM 56N")["pending"]
    data = run(app, k, choices[0])["current"]
    assert data["crs"] == 32756
    assert data["origins"]["target"]["turn"] == 4
    assert data["origins"]["sourceCrs"]["quote"] == "EPSG:4326"
    name = run(app, k, "标题改成南区测点")["current"]
    assert name["query"]["target"] == 32756
    reverse = run(app, k, "转回经纬度")["current"]
    assert reverse["crs"] == 4326 and reverse["rows"][0]["east"] == 151.2
    assert all("Web" not in n for n in reverse["notices"])
    assert run(app, k, "撤回")["current"] == name
    assert app.db.lineage(k, 3)[-1]["command"] == "crs.utm"


def test_K02_01_never_suggest_if_boundary_or_zone_conflict(tmp_path):
    assert not describe("crs.utm_suggest")["modifies"]
    for bad in ([[114, 30]], [[117, 0]], [[115, 30], [121, 30]], [[117, -1], [117, 1]]):
        result = execute("crs.utm_suggest", {}, points(4326, bad))
        assert result.outcome == "unchanged" and result.result["candidate"] is None
    app = Service(Project(tmp_path / "分带.smartapp"))
    k = app.db.create()
    half = run(app, k, "转成UTM 49", points())
    assert not half["current"] and half["pending"]
    assert "32650" not in str(half["entries"][-1]["options"])
    assert run(app, k, "UTM 50N")["current"]["crs"] == 32650


def test_K03_06_utm_cli(tmp_path):
    f = tmp_path / "点.csv"
    f.write_text("id,lon,lat,epsg\nP001,117,30,4326", encoding="utf8")
    code, out = invoke("crs.utm", "--params", '{"target":32650}', "--input", str(f))
    assert code == 0 and out["results"][0]["result"]["crs"] == 32650
