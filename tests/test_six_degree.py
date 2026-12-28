"""CGCS2000 six-degree sources and destinations use the local EPSG registry."""

import pytest
from pyproj import CRS, Transformer
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import layer
from test_lineage import run


def points(code=4490, lon=115.0, lat=30.0):
    coord = Transformer.from_crs(4490, code, always_xy=True, allow_ballpark=False).transform(lon, lat)
    return [layer("东区", "Point", [list(coord)], code)]


@pytest.mark.parametrize("code", range(4491, 4513))
def test_K02_03_six_degree_registry_axes_inverse_and_prefix(code):
    crs = CRS.from_epsg(code)
    w, s, e, n = crs.area_of_use.bounds
    lon, lat = (w + e) / 2, (s + n) / 2
    params = {p.name: p.value for p in crs.coordinate_operation.params}
    meridian = int(params["Longitude of natural origin"])
    prefix = params["False easting"] > 1000000
    q = {"title": "换带", "width": 6, "meridian": meridian, "prefix": prefix}
    r = execute("crs.project", q, points(4490, lon, lat))
    assert not r.error and r.result["crs"] == code and r.result["roundtripMm"] < 0.1
    row = r.result["rows"][0]
    expected = Transformer.from_crs(4490, code, always_xy=True).transform(lon, lat)
    assert (row["east"], row["north"]) == pytest.approx(expected, rel=0, abs=0.0001)
    reverse = execute("crs.geographic", {"title": "反算"}, points(code, lon, lat))
    assert not reverse.error and reverse.result["roundtripMm"] < 0.1


@pytest.mark.parametrize(
    "phrase",
    [
        "把点表换带到2000六度带117度，加带号",
        "转换到 CGCS2000 6 度分带第 20 带，带上带号",
        "换带至 EPSG:4498",
    ],
)
def test_K02_03_K07_03_switch_width_reopen_and_undo(tmp_path, phrase):
    root = tmp_path / "换带.smartapp"
    svc = Service(Project(root))
    k = svc.db.create()
    first = run(svc, k, phrase, points(4547))["current"]
    assert first["crs"] == 4498 and first["query"]["width"] == 6
    assert first["origins"]["width"]["source"] == "user"
    off = run(svc, k, "去掉带号")["current"]
    assert off["crs"] == 4509 and off["rows"][0]["east"] < 1e6
    svc = Service(Project(root))
    target = run(svc, k, "换带到三度带114度")["current"]
    assert target["crs"] == 4547 and target["roundtripMm"] < 0.1
    assert run(svc, k, "撤销")["current"] == off


def test_K02_02_six_degree_refuses_wrong_meridian_zone_or_datum():
    q = {"title": "六度带", "width": 6, "meridian": 117, "prefix": True}
    assert execute("crs.project", q | {"meridian": 114}, points()).error
    assert execute("crs.project", q, [layer("WGS84", "Point", [[115, 30]], 4326)]).error == "datum"
    assert execute("crs.project", q, points(4490, 113.5, 30)).error == "band"
    bad = layer("带号", "Point", [[19500000, 3320000]], 4498)
    assert execute("crs.geographic", {"title": "逆算"}, [bad]).error == "prefix"


def test_K07_03_ask_six_degree_without_guessing(tmp_path):
    svc = Service(Project(tmp_path / "补答.smartapp"))
    k = svc.db.create()
    state = run(svc, k, "转成六度带，加带号", points())
    assert not state["current"] and "六度带" in state["entries"][-1]["answer"]
    run(svc, k, "查看版本树")
    result = run(svc, k, "第20带")["current"]
    assert result["crs"] == 4498
    assert result["origins"]["width"]["turn"] == 1
