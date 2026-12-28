import json
import math

import pytest
from pyproj import Transformer
from sa_agent.work import Service
from sa_spec import zh
from sa_tools.project import Project
from sa_tools.registry import execute
from test_csv_points import table
from test_gis import Q, box, layer
from test_service import ready


def web(points, source=4326, target=3857):
    return execute("crs.web", {"target": target}, [layer("测点", "Point", points, source)])


def test_K02_02_K02_03_web_mercator():
    result = web([[114, 30], [0, 0], [-180, 10], [180, 10]]).result
    assert result["crs"] == 3857 and result["unit"] == "m" and result["roundtripMm"] < 0.1
    rows = result["rows"]
    assert rows[0]["east"] == pytest.approx(6378137 * math.radians(114), abs=1e-4)
    assert rows[0]["north"] == pytest.approx(6378137 * math.asinh(math.tan(math.radians(30))), abs=1e-4)
    assert rows[2]["east"] == -rows[3]["east"]
    inverse = web([[r["east"], r["north"]] for r in rows], 3857, 4326)
    assert inverse.result["roundtripMm"] < 0.1
    assert inverse.result["rows"][0]["east"] == pytest.approx(114)
    assert inverse.result["rows"][0]["north"] == pytest.approx(30)
    assert inverse.result["unit"] == "degree"


@pytest.mark.parametrize(
    ("source", "good", "bad", "message"),
    [
        (4326, [114, 30], [181, 30], "经纬度越界"),
        (4326, [114, 30], [114, -91], "经纬度越界"),
        (3857, [12690422, 3320000], [38500000, 3320000], "计算投影适用区域"),
        (3857, [0, 0], [math.nextafter(6378137 * math.pi, math.inf), 0], "计算投影适用区域"),
    ],
)
def test_K02_02_never_wrap_longitudes(source, good, bad, message):
    assert not web([good], source).error
    result = web([good, bad], source)
    assert result.error and message in zh.ERRORS[result.error] and not result.result
    report = execute("data.check", {}, [layer("point", "Point", [bad], source)])
    assert report.result["issues"]
    if source == 4326:
        f = table(f"id,lon,lat,EPSG\n001,{bad[0]},{bad[1]},4326")
        issue = execute("crs.web", {"target": 3857}, [f]).error
        assert message in zh.ERRORS[issue]


def test_K02_03_no_silent_datum_or_metric_use():
    assert web([[114, 30]], 4490).error
    assert web([[114, 89]]).error
    assert web([[114, 90]]).error
    assert web([[114, 30]], 4326, 4490).error
    untagged = layer("点", "Point", [[114, 30]])
    obj = json.loads(untagged.content)
    del obj["crs"]
    untagged.content = json.dumps(obj)
    assert execute("crs.web", {"target": 3857}, [untagged]).error == "web_datum"
    # Web coordinates have metres as units but must not be used directly for parcel area.
    tr = Transformer.from_crs(32650, 3857, always_xy=True)
    water = layer("点", "Point", [list(tr.transform(500000, 3300000))], 3857)
    ring = [[list(tr.transform(*p)) for p in box(500300)[0]]]
    parcel = layer("面", "Polygon", [ring], 3857)
    reply = execute("gis.near", Q, [water, parcel])
    assert reply.result["crs"] == 32650 and reply.result["mu"] == pytest.approx(15)


@pytest.mark.parametrize("text", ["转成 Web 墨卡托", "投影到网页墨卡托", "转为伪墨卡托"])
def test_K18_04_web_followup(tmp_path, text):
    s = Service(Project(tmp_path / "投影.smartapp"))
    k = s.db.create()
    s.submit(k, text, [table("点号,经度,纬度,EPSG\n001,114,30,4326")])
    assert ready(s, k)["current"]["crs"] == 3857
    s.submit(k, "把标题改为网页点位", [])
    assert ready(s, k)["current"]["query"]["title"] == "网页点位"
    s.submit(k, "转回 WGS84 经纬度", [])
    assert ready(s, k)["current"]["crs"] == 4326
    assert s.db.lineage(k, 3)[-1]["command"] == "crs.web"
