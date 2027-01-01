"""A pixel count is defined only when there are pixels to assess."""

import json

import pytest
from sa_tools.layer_links import lookup_changed
from test_cli import invoke
from test_legacy_zone_rows import unstamped
from test_legacy_zone_totals import original_layout
from test_lineage import run
from test_parcel_lookup import BUFFER, mapped, parcel
from test_zonal_lookup import zone_map


@pytest.mark.parametrize("original", [True, False])
def test_K01_05_K03_01_K07_06_K18_03_keep_observed_zero_and_missing_counts_separate(tmp_path, original):
    path = tmp_path / "逐块计数.smartapp"
    app, key, _ = zone_map(path)
    if original:
        unstamped(app, key, lambda data: original_layout(data, drawings=False))
    before = app.state(key, strict_result=True)["current"]
    for name, valid, changed in [
        ("0", 0, None),
        ("1", None, None),
        ("2", 1, 0),
        ("3", None, None),
        ("4", None, None),
        ("5", 2, 1),
        ("6", 0, None),
    ]:
        expected = parcel(app, key, parcel_id=name).result
        for field, count in [("change_count", changed), ("valid_count", valid)]:
            params = {"zone_metric": field, "parcel_id": name}
            reply = parcel(app, key, **params)
            assert reply.error is None and reply.outcome == "unchanged"
            assert reply.result == {**expected, "zoneCount": {"field": field, "count": count}}
            assert lookup_changed(key, 1, {"parcelLookup": reply.result})
            if name == "0":
                code, out = invoke(
                    "project.parcels",
                    "--project",
                    str(path),
                    "--chat",
                    key,
                    "--params",
                    json.dumps(params),
                )
                assert code == 0 and out["results"][0]["result"] == reply.result
    assert before == app.state(key, strict_result=True)["current"]


def test_K01_05_K07_06_K18_03_read_only_the_requested_version(tmp_path):
    app, key, _ = zone_map(tmp_path / "两种阈值.smartapp")
    latest = run(app, key, "阈值改成4")["current"]
    assert latest["version"] == 2
    query = {"parcel_id": "5", "zone_metric": "change_count"}
    assert parcel(app, key, **query).result["zoneCount"]["count"] == 2
    assert parcel(app, key, version=1, **query).result["zoneCount"]["count"] == 1
    assert app.state(key, strict_result=True)["current"] == latest
    assert parcel(app, key, **(query | {"parcel_id": "05"})).error == "parcel_missing"
    for other in [{"change_only": True}, {"identifier_source": True}, {"area_unit": "亩"}]:
        assert parcel(app, key, **(query | other)).error == "params"
    app, key, _ = mapped(tmp_path / "缓冲区.smartapp", BUFFER)
    assert parcel(app, key, **query).error == "parcel_change"
