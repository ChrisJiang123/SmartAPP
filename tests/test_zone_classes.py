"""Read the change classes assigned to a single parcel, including historical versions."""

import json

import pytest
from test_cli import invoke
from test_legacy_zone_rows import unstamped
from test_legacy_zone_totals import original_layout
from test_lineage import run
from test_parcel_lookup import BUFFER, mapped, parcel
from test_zonal_lookup import zone_map

FIELDS = ("increase_count", "decrease_count", "stable_count")


@pytest.mark.parametrize("original", [False, True])
def test_K01_05_K03_01_K07_06_K18_03_three_kinds_of_valid_observations(tmp_path, original):
    path = tmp_path / "逐类计数.smartapp"
    app, key, _ = zone_map(path)
    if original:
        unstamped(app, key, lambda data: original_layout(data, drawings=False))
    before = app.state(key, strict_result=True)
    # At threshold 5, differences -5 and +4 belong to ID 5. The shared
    # zero difference goes to ID 2, and the +5 in the first column is outside.
    for name, classes in [
        ("0", (None, None, None)),
        ("1", (None, None, None)),
        ("2", (0, 0, 1)),
        ("3", (None, None, None)),
        ("4", (None, None, None)),
        ("5", (0, 1, 1)),
        ("6", (None, None, None)),
    ]:
        plain = parcel(app, key, parcel_id=name).result
        for field, count in zip(FIELDS, classes, strict=True):
            params = {"parcel_id": name, "zone_metric": field}
            reply = parcel(app, key, **params)
            assert reply.error is None and reply.outcome == "unchanged"
            assert reply.result == {**plain, "zoneCount": {"field": field, "count": count}}
            if name == "5":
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
    assert app.state(key, strict_result=True) == before


@pytest.mark.parametrize("field,old,new", list(zip(FIELDS, (0, 1, 1), (1, 1, 0), strict=True)))
def test_K07_06_K18_03_use_the_version_threshold_and_keep_the_current_map(tmp_path, field, old, new):
    app, key, _ = zone_map(tmp_path / "两版对照.smartapp")
    latest = run(app, key, "阈值改成4")["current"]
    query = {"parcel_id": "5", "zone_metric": field}
    assert parcel(app, key, **query).result["zoneCount"]["count"] == new
    assert parcel(app, key, version=1, **query).result["zoneCount"]["count"] == old
    assert parcel(app, key, **(query | {"parcel_id": "05"})).error == "parcel_missing"
    for other in ({"change_only": True}, {"measurement": "area"}, {"identifier_source": True}):
        assert parcel(app, key, **query, **other).error == "params"
    assert app.state(key, strict_result=True)["current"] == latest
    app, key, _ = mapped(tmp_path / "距离.smartapp", BUFFER)
    assert parcel(app, key, **query).error == "parcel_change"
