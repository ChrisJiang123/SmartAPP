"""A missing observation is different from a measured zero on the change map."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_cli import invoke
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, mapped, parcel
from test_zonal import parcels

ZONAL_ASK = "比较两期影像，第1波段，阈值5，按地块统计变化面积，地块的源坐标系为 EPSG:4547"
# Pixel centres at east offsets 5,15,25,35 and north offsets -5,-15 m.
# The lower left centre is shared; ownership goes to ID 2 before 3.
ENVELOPES = [
    (30, -10, 40, 0),
    (1, -2, 2, -1),
    (5, -18, 9, -12),
    (1, -19, 5, -11),
    (60, -10, 70, 0),
    (10, -10, 30, 0),
    (10, -20, 30, -10),
]


def zone_map(path):
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, ZONAL_ASK, [*pair(), parcels(ENVELOPES)])
    assert state["current"]["version"] == 1
    return app, key, state["current"]


@pytest.mark.parametrize(
    "key_id,status,valid,changed,area,expected",
    [
        ("0", "no_valid", 0, 0, None, "没有有效像元"),
        ("1", "no_center", 0, 0, None, "没有像元中心"),
        ("2", "observed", 1, 0, 0, "变化面积为 0"),
        ("3", "shared_only", 0, 0, None, "边界"),
        ("4", "outside_grid", 0, 0, None, "影像范围外"),
        ("5", "observed", 2, 1, 100, "变化面积为 100"),
        ("6", "no_valid", 0, 0, None, "没有有效像元"),
    ],
)
def test_K03_01_K03_06_K07_06_K18_03_one_parcel_does_not_inherit_the_map_total(
    tmp_path, key_id, status, valid, changed, area, expected
):
    path = tmp_path / "按编号复核.smartapp"
    app, key, first = zone_map(path)
    params = {"parcel_id": key_id, "change_only": True}
    reply = parcel(app, key, **params)
    assert not reply.error and reply.outcome == "unchanged"
    report = reply.result
    assert report["id"] == key_id and report["analysis"] == "change" and report["version"] == 1
    assert report["mapped"] is (key_id != "4") and "hit" not in report
    zone = report["zone"]
    assert (zone["status"], zone["valid"], zone["changed"], zone["area"]) == (
        status,
        valid,
        changed,
        area,
    )
    assert "geometry" not in str(report) and "archive" not in str(report)
    code, out = invoke(
        "project.parcels", "--project", str(path), "--chat", key, "--params", json.dumps(params)
    )
    assert code == 0 and out["results"][0]["result"] == report
    for phrase in (
        f"定位地块{key_id}",
        f"地块编号{key_id}的变化面积是多少",
        f"第1版的地块{key_id}变化了多少",
    ):
        state = run(app, key, phrase)
        assert state["current"] == first
        entry = state["entries"][-1]
        assert entry["parcelLookup"] == report
        assert expected in entry["answer"] and f"地块“{key_id}”" in entry["answer"]
        if area is None:
            assert "平方米" not in entry["answer"] and "变化面积为 0" not in entry["answer"]


@pytest.mark.parametrize("task", [NEAR, BUFFER])
def test_K07_06_K07_16_change_area_is_not_whole_area_or_buffer_coverage(tmp_path, task):
    app, key, first = mapped(tmp_path / "另一个图.smartapp", task)
    attempt = run(app, key, "地块0的变化面积是多少")
    entry = attempt["entries"][-1]
    assert attempt["current"] == first and "parcelLookup" not in entry
    assert "两期影像" in entry["answer"] and "平方米" not in entry["answer"]
    assert parcel(app, key, parcel_id="0", change_only=True).error == "parcel_change"
    assert parcel(app, key, parcel_id="0", change_only="true").error == "params"


def test_K03_02_K07_06_unknown_id_is_not_an_absent_observation(tmp_path):
    app, key, first = zone_map(tmp_path / "没有地块.smartapp")
    assert parcel(app, key, parcel_id="04").error == "parcel_missing"
    attempt = run(app, key, "地块04的变化面积是多少")
    entry = attempt["entries"][-1]
    assert "完全相同的地块编号" in entry["answer"] and "parcelLookup" not in entry
    assert attempt["current"] == first
