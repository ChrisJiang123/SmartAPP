"""Read a single saved measurement without recomputing the map."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, mapped, parcel, shapes
from test_zonal_lookup import zone_map


@pytest.mark.parametrize(
    "query,identifier,field,expected",
    [
        (NEAR, "0", "distance", 500),
        (NEAR, "0", "area", 10000),
        (BUFFER, "0", "covered", 10000),
        (BUFFER, "0", "remaining", 0),
        (BUFFER, "2", "distance", 900),
        (BUFFER, "2", "covered", 0),
        (BUFFER, "2", "remaining", 10000),
        (BUFFER, "1", "area", 10000),
    ],
)
def test_K03_01_K03_06_K07_06_single_parcel_measurement(tmp_path, query, identifier, field, expected):
    # Squares of side 100 m at distances 500, 700 and 900 m.
    folder = tmp_path / "单项明细.smartapp"
    app, key, first = mapped(folder, query)
    params = {"parcel_id": identifier, "measurement": field}
    reply = parcel(app, key, **params)
    assert not reply.error and reply.outcome == "unchanged"
    report = reply.result
    assert report["version"] == first["version"] and report["measurement"] == field
    assert report["row"]["id"] == identifier and report["row"][field] == expected
    assert "measurement" not in parcel(app, key, parcel_id=identifier).result
    code, out = invoke(
        "project.parcels", "--project", str(folder), "--chat", key, "--params", json.dumps(params)
    )
    assert code == 0 and out["results"][0]["result"] == report


def test_K07_06_K07_16_no_record_is_not_an_observed_zero(tmp_path):
    app, key, _ = mapped(tmp_path / "没入选.smartapp")
    result = parcel(app, key, parcel_id="2", measurement="distance")
    assert not result.error and result.result["measurement"] == "distance"
    assert not result.result["hit"] and "row" not in result.result
    for field in ("covered", "remaining"):
        assert parcel(app, key, parcel_id="0", measurement=field).error == "parcel_coverage"
    app, key, _ = zone_map(tmp_path / "变化图.smartapp")
    for field in ("distance", "area", "covered", "remaining"):
        assert parcel(app, key, parcel_id="5", measurement=field).error == "parcel_measure"


def test_K03_02_K07_06_distance_only_to_the_requested_feature(tmp_path):
    params = {"parcel_id": "0", "measurement": "distance", "site_label": "水源"}
    app, key, _ = mapped(tmp_path / "周边.smartapp")
    answer = parcel(app, key, **params)
    assert not answer.error and answer.result["site_label"] == "水源"
    assert parcel(app, key, **(params | {"site_label": "学校"})).error == "parcel_site"
    app, key, _ = mapped(tmp_path / "未指明对象.smartapp", BUFFER)
    assert parcel(app, key, **params).error == "parcel_site"
    app, key, _ = mapped(tmp_path / "指明水源.smartapp", "水源周边800米缓冲区")
    answer = parcel(app, key, **params)
    assert not answer.error and answer.result["site_label"] == "水源"
    assert parcel(app, key, **(params | {"site_label": "医院"})).error == "parcel_site"
    app = Service(Project(tmp_path / "图名不代表地物.smartapp"))
    key = app.db.create()
    inputs = shapes(("0", "1", "2"))
    inputs[0].name = "学校.geojson"
    # Use a neutral request. The default map title alone cannot identify water.
    assert run(app, key, "500米以内的地块有哪些", inputs)["current"]
    assert parcel(app, key, **params).error == "parcel_site"
    assert "measurement" in describe("project.parcels")["defaults"]


@pytest.mark.parametrize(
    "bad",
    [
        {"measurement": "mu"},
        {"measurement": 1},
        {"measurement": ["area"]},
        {"measurement": "area", "change_only": True},
        {"site_label": "水源"},
        {"measurement": "area", "site_label": "水源"},
        {"measurement": "distance", "site_label": False},
        {"measurement": "distance", "site_label": " "},
    ],
)
def test_K03_02_reject_conflicting_measurements(bad):
    assert execute("project.parcels", {"parcel_id": "0", **bad}, []).error == "params"


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "reference,region,expected",
    [
        ("点位", "水源区地块", False),
        ("学校", "水源区地块", False),
        ("水源", "学校周边地块", True),
        ("水源与医院", "地块", False),
        ("水源", "水源区地块", True),
    ],
)
def test_K03_02_K07_06_only_a_reference_file_can_establish_water(
    tmp_path, reverse, reference, region, expected
):
    app = Service(Project(tmp_path / "原版参照.smartapp"))
    key = app.db.create()
    inputs = shapes(("0", "1", "2"))
    inputs[0].name = reference + ".geojson"
    inputs[1].name = region + ".geojson"
    state = run(app, key, "500米以内的地块有哪些", inputs[::-1] if reverse else inputs)
    params = {"parcel_id": "0", "measurement": "distance"}
    assert parcel(app, key, **params).result["row"]["distance"] == 500
    answer = parcel(app, key, **params, site_label="水源")
    if expected:
        assert not answer.error and answer.result["site_label"] == "水源"
    else:
        assert answer.error == "parcel_site" and not answer.result
    assert app.db.read(key)["current"] == state["current"]
