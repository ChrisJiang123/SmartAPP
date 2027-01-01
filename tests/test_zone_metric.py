"""The two rates use different denominators, even on the same parcel."""

import json

import pytest
from sa_tools.layer_links import lookup_changed
from test_cli import invoke
from test_legacy_zone_rows import unstamped
from test_legacy_zone_totals import original_layout
from test_parcel_lookup import BUFFER, NEAR, mapped, parcel
from test_zonal_lookup import zone_map


@pytest.mark.parametrize("early", [False, True])
def test_K01_05_K03_01_K07_06_K18_03_two_pixel_ratios_and_absent_denominators(tmp_path, early):
    path = tmp_path / "像元比例.smartapp"
    app, key, _ = zone_map(path)
    if early:
        unstamped(app, key, lambda data: original_layout(data, drawings=False))
    current = app.state(key, strict_result=True)["current"]
    for label, changed, valid, pixels, change_rate, valid_rate in [
        ("5", 1, 2, 2, 50, 100),
        ("0", 0, 0, 1, None, 0),
        ("1", 0, 0, 0, None, None),
        ("2", 0, 1, 1, 0, 100),
        ("3", 0, 0, 0, None, None),
        ("4", 0, 0, 0, None, None),
        ("6", 0, 0, 2, None, 0),
    ]:
        original = parcel(app, key, parcel_id=label).result
        assert "zoneMetric" not in original
        for field, numerator, denominator, rate in [
            ("change_percent", changed, valid, change_rate),
            ("valid_percent", valid, pixels, valid_rate),
        ]:
            params = {"version": 1, "parcel_id": label, "zone_metric": field}
            reply = parcel(app, key, **params)
            assert reply.error is None and reply.outcome == "unchanged"
            metric = {
                "field": field,
                "numerator": numerator,
                "denominator": denominator,
                "percent": rate,
            }
            assert reply.result == {**original, "zoneMetric": metric}
            assert lookup_changed(key, 1, {"parcelLookup": reply.result})
            if field == "change_percent" and label in ("5", "0"):
                code, output = invoke(
                    "project.parcels",
                    "--params",
                    json.dumps(params),
                    "--project",
                    str(path),
                    "--chat",
                    key,
                )
                assert code == 0 and output["results"][0]["result"] == reply.result
    assert app.state(key, strict_result=True)["current"] == current


@pytest.mark.parametrize("task", [BUFFER, NEAR])
def test_K07_06_K18_03_refuse_unrelated_layers_and_mixed_requests(tmp_path, task):
    app, key, _ = mapped(tmp_path / "同一编号.smartapp", task)
    params = {"parcel_id": "0", "zone_metric": "change_percent"}
    assert parcel(app, key, **params).error == "parcel_change"
    for other in (
        {"measurement": "coverage_percent"},
        {"measurement": "distance"},
        {"identifier_source": True},
        {"change_only": True},
        {"area_unit": "亩"},
        {"site_label": "水源"},
        {"zone_metric": True},
        {"zone_metric": "area"},
    ):
        assert parcel(app, key, **(params | other)).error == "params"
