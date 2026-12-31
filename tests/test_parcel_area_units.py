"""A one-off unit question must not edit a map or convert the wrong part of a parcel."""

import json

import pytest
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_parcel_lookup import BUFFER, NEAR, mapped, parcel


@pytest.mark.parametrize(
    "unit,whole",
    [
        ("平方米", 10000),
        ("亩", 15),
        ("公顷", 1),
        ("平方公里", 0.01),
    ],
)
def test_K03_01_K03_06_K07_06_K07_16_read_one_area_in_an_explicit_unit(tmp_path, unit, whole):
    path = tmp_path / "地块单位.smartapp"
    app, key, first = mapped(path, BUFFER)
    for identifier, measurement, expected in [
        ("0", "area", whole),
        ("0", "covered", whole),
        ("0", "remaining", 0),
        ("2", "covered", 0),
        ("2", "remaining", whole),
    ]:
        params = {"parcel_id": identifier, "measurement": measurement}
        raw = parcel(app, key, **params).result
        assert "displayArea" not in raw
        answer = parcel(app, key, **params, area_unit=unit)
        assert answer.outcome == "unchanged" and not answer.error
        item = answer.result
        assert item["row"] == raw["row"] and item["displayUnit"] == unit
        assert item["displayArea"] == expected and item["displayFactor"] == whole / 10000
        assert ("平方米" in "".join(answer.notices)) == (unit != "平方米")
    args = {"parcel_id": "1", "measurement": "remaining", "area_unit": unit}
    part = parcel(app, key, **args).result
    assert 0 < part["row"]["remaining"] < 10000
    assert part["displayArea"] == part["row"]["remaining"] * (whole / 10000)
    code, out = invoke(
        "project.parcels", "--project", str(path), "--chat", key, "--params", json.dumps(args)
    )
    assert code == 0 and out["results"][0]["result"] == part
    assert app.db.read(key)["current"] == first and len(app.db.read(key)["entries"]) == 1
    assert "area_unit" in describe("project.parcels")["defaults"]


def test_K07_06_K07_16_no_row_is_distinct_from_a_measured_zero(tmp_path):
    app, key, first = mapped(tmp_path / "周边地块.smartapp", NEAR)
    answer = parcel(app, key, parcel_id="1", measurement="area", area_unit="亩")
    assert not answer.error and not answer.result["hit"] and "row" not in answer.result
    assert "displayArea" not in answer.result and not answer.notices
    for field in ("covered", "remaining"):
        assert (
            parcel(app, key, parcel_id="0", measurement=field, area_unit="亩").error == "parcel_coverage"
        )
    assert app.db.read(key)["current"] == first


@pytest.mark.parametrize(
    "extra",
    [
        {"area_unit": "亩"},
        {"area_unit": "公顷", "change_only": True},
        {"area_unit": "亩", "measurement": "distance"},
        {"area_unit": "公顷", "measurement": "area", "site_label": "水源"},
        {"area_unit": False, "measurement": "covered"},
        {"area_unit": "m", "measurement": "area"},
        {"area_unit": "英亩", "measurement": "remaining"},
    ],
)
def test_K03_02_K18_03_area_only_accepts_a_matching_metric(extra):
    assert execute("project.parcels", {"parcel_id": "0", **extra}, []).error == "params"
