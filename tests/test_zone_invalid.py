"""Missing pixels are countable even where no valid change can be measured."""

import json

import pytest
from test_cli import invoke
from test_legacy_zone_rows import unstamped
from test_legacy_zone_totals import original_layout
from test_lineage import run
from test_parcel_lookup import BUFFER, mapped, parcel
from test_zonal_lookup import zone_map

INVALID_FIELDS = (
    "invalid_count",
    "before_only_invalid_count",
    "after_only_invalid_count",
    "both_invalid_count",
)


@pytest.mark.parametrize("original", [False, True])
def test_K01_05_K03_01_K07_06_K18_03_excluded_centres_belong_to_one_group(tmp_path, original):
    path = tmp_path / "缺测分期.smartapp"
    app, key, _ = zone_map(path)
    if original:
        unstamped(app, key, lambda z: original_layout(z, drawings=False))
    initial = app.state(key, strict_result=True)
    # NoData is 255. The top right is 255 -> 255. Below ID 5, the two
    # centres in ID 6 are 255 -> 70 and 10 -> 255 respectively.
    for name, counts in [
        ("0", (1, 0, 0, 1)),
        ("1", (None,) * 4),
        ("2", (0, 0, 0, 0)),
        ("3", (None,) * 4),
        ("4", (None,) * 4),
        ("5", (0, 0, 0, 0)),
        ("6", (2, 1, 1, 0)),
    ]:
        plain = parcel(app, key, parcel_id=name).result
        for field, expected in zip(INVALID_FIELDS, counts, strict=True):
            params = {"parcel_id": name, "zone_metric": field}
            reply = parcel(app, key, **params)
            assert not reply.error and reply.outcome == "unchanged"
            assert reply.result == {**plain, "zoneCount": {"field": field, "count": expected}}
            if name == "6":
                code, doc = invoke(
                    "project.parcels",
                    "--project",
                    str(path),
                    "--chat",
                    key,
                    "--params",
                    json.dumps(params),
                )
                assert code == 0 and doc["results"][0]["result"] == reply.result
    assert app.state(key, strict_result=True) == initial


def test_K03_01_K07_06_K18_03_invalid_counts_are_not_change_counts(tmp_path):
    app, key, _ = zone_map(tmp_path / "变化判定.smartapp")
    latest = run(app, key, "阈值改成4")["current"]
    params = {"parcel_id": "0", "zone_metric": "invalid_count"}
    reply = parcel(app, key, version=1, **params)
    assert reply.result["version"] == 1 and reply.result["zoneCount"]["count"] == 1
    assert parcel(app, key, **params).result["version"] == 2
    assert parcel(app, key, **(params | {"parcel_id": "00"})).error == "parcel_missing"
    for other in ({"change_only": True}, {"measurement": "area"}, {"identifier_source": True}):
        assert parcel(app, key, **params, **other).error == "params"
    assert app.state(key, strict_result=True)["current"] == latest
    app, key, _ = mapped(tmp_path / "缓冲区.smartapp", BUFFER)
    assert parcel(app, key, **params).error == "parcel_change"
