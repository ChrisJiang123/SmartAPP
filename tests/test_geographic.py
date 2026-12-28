import json
import math

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_gis import layer
from test_projection import points
from test_service import ready

GEO = {"title": "经纬度"}


def projected(prefix=False):
    return [
        layer(
            "测点",
            "Point",
            [[38500000 if prefix else 500000, 3320113.3978450196]],
            4526 if prefix else 4547,
        )
    ]


@pytest.mark.parametrize("prefix", [True, False])
def test_K02_03_inverse_projection(prefix):
    files = projected(prefix)
    r = execute("crs.geographic", GEO, files)
    assert not r.error and r.result["crs"] == 4490 and r.result["unit"] == "degree"
    point = r.result["rows"][0]
    assert abs(point["east"] - 114) < 1e-10 and abs(point["north"] - 30) < 1e-10
    assert r.result["roundtripMm"] < 0.1
    assert describe("crs.suggest")["modifies"] is False
    assert execute("crs.suggest", {}, files).result["meridian"] == 114
    assert execute("crs.geographic", GEO | {"prefix": False}, files).error == "params"


@pytest.mark.parametrize(
    "code,point",
    [
        (4326, [114, 30]),
        (4526, [39500000, 3320000]),
        (4513, [500000, 3320000]),
        (4547, [38500000, 3320000]),
        (4490, [30, 114]),
    ],
)
def test_K02_02_inverse_reject_bad_source(code, point):
    for name, q in [("crs.geographic", GEO), ("crs.suggest", {})]:
        result = execute(name, q, [layer("点", "Point", [point], code)])
        assert result.error and result.outcome == "projectUnchanged" and not result.result


@pytest.mark.parametrize(
    "positions", [[[112.5, 30]], [[115.5, 30]], [[114, 30], [117, 30]], [[114, 21.52]], [[114, 45.45]]]
)
def test_K02_01_no_guess_at_edges_or_across_bands(positions):
    report = execute("crs.suggest", {}, [layer("点", "Point", positions, 4490)])
    assert report.outcome == "unchanged" and report.result["meridian"] is None


@pytest.mark.parametrize(
    "text", ["转成经纬度", "把这些测点转成CGCS2000经纬度", "反算经纬度", "转换到 EPSG:4490"]
)
def test_K02_01_K18_04_chat_inverse(tmp_path, text):
    svc = Service(Project(tmp_path / "点.smartapp"))
    key = svc.db.create()
    svc.submit(key, text, projected())
    state = ready(svc, key)
    assert state["current"]["crs"] == 4490
    assert svc.db.lineage(key, 1)[0]["command"] == "crs.geographic"
    svc.submit(key, "把图名改为经纬度点表", [])
    assert ready(svc, key)["current"]["query"]["title"] == "经纬度点表"


@pytest.mark.parametrize("reply", ["114度", "中央经线114°", "第38带"])
def test_K07_03_ask_then_resume(tmp_path, reply):
    folder = tmp_path / "点.smartapp"
    svc = Service(Project(folder))
    key = svc.db.create()
    svc.submit(key, "把这批坐标转成2000三度带，加带号", points())
    first = ready(svc, key)
    assert first["current"] is None and first["pending"] and "114" in first["entries"][-1]["options"][0]
    svc = Service(Project(folder))
    svc.submit(key, reply, [])
    result = ready(svc, key)["current"]
    assert result["crs"] == 4526 and result["version"] == 1
    svc.submit(key, "转回经纬度", [])
    second = ready(svc, key)
    assert second["current"]["crs"] == 4490 and second["before"] is None


def test_K07_03_missing_datum_never_assumed():
    source = points()[0]
    parsed = json.loads(source.content)
    del parsed["crs"]
    source.content = json.dumps(parsed)
    assert execute("crs.geographic", GEO, [source]).error == "datum"


def test_K07_03_retry_invalid_meridian(tmp_path):
    service = Service(Project(tmp_path / "追问.smartapp"))
    chat = service.db.create()
    service.submit(chat, "转成2000坐标", points())
    state = ready(service, chat)
    assert state["entries"][-1]["options"] == ["CGCS2000 经纬度", "CGCS2000 三度带"]
    service.submit(chat, "CGCS2000 三度带", [])
    assert ready(service, chat)["entries"][-1]["askMeridian"]
    service.submit(chat, "115度", [])
    invalid = ready(service, chat)
    assert invalid["current"] is None and invalid["pending"]
    service.submit(chat, "中央经线 114°", [])
    assert ready(service, chat)["current"]["crs"] == 4547


def test_K02_01_limits():
    from sa_crs.zones import strictly_inside, three_degree_limits

    assert three_degree_limits((82.49, 27, 85.51, 40), central_meridian_deg=84) == (82.5, 27, 85.5, 40)
    limits = (114, 0, 120, 84)
    assert strictly_inside([math.nextafter(114, 120), 1, 119, 83], limits)
    assert not strictly_inside((114, 1, 119, 83), limits)
    assert not strictly_inside((115, 1, 119, math.nan), limits)
