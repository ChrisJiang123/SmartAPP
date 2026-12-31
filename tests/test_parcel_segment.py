"""Tie handling and distance endpoints in easting/northing, not viewport pixels."""

from copy import deepcopy

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from test_gis import files, layer
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, mapped, parcel


def point(east, north):
    return {"east": east, "north": north}


def segment(parcel_east, parcel_north, site_east, site_north, ties=1):
    return {
        "parcel": point(parcel_east, parcel_north),
        "reference": point(site_east, site_north),
        "ties": ties,
    }


@pytest.mark.parametrize(
    "query,key,expected",
    [
        (NEAR, "0", segment(500500, 3300000, 500000, 3300000)),
        (BUFFER, "1", segment(500700, 3300000, 500000, 3300000)),
        (BUFFER, "2", segment(499100, 3300000, 500000, 3300000)),
    ],
)
def test_K03_06_K07_06_K18_03_show_shortest_line_from_the_selected_parcel(
    tmp_path, query, key, expected
):
    app, chat, first = mapped(tmp_path / "最近距离.smartapp", query)
    reply = parcel(app, chat, parcel_id=key, measurement="distance")
    assert not reply.error and reply.result["segment"] == expected
    assert reply.result["crs"] == 4547 and reply.outcome == "unchanged"
    assert "segment" not in parcel(app, chat, parcel_id=key, measurement="area").result
    assert "segment" not in parcel(app, chat, parcel_id=key).result
    if query == NEAR:
        assert "segment" not in parcel(app, chat, parcel_id="2", measurement="distance").result
    followup = run(app, chat, f"地块{key}的距离是多少")
    assert followup["entries"][-1]["parcelLookup"] == reply.result
    assert followup["current"] == first


@pytest.mark.parametrize(
    "kind,positions,expected,metres",
    [
        ("Point", [[500530, 3300040]], segment(500530, 3300040, 500530, 3300040), 0),
        (
            "Point",
            [[500900, 3300050], [500400, 3300040]],
            segment(500500, 3300040, 500400, 3300040),
            100,
        ),
        (
            "Point",
            [[500700, 3300050], [500400, 3300040]],
            segment(500600, 3300050, 500700, 3300050, 2),
            100,
        ),
        (
            "Point",
            [[500400, 3300040], [500700, 3300050]],
            segment(500500, 3300040, 500400, 3300040, 2),
            100,
        ),
        (
            "LineString",
            [[[500400, 3300050], [500450, 3300050]]],
            segment(500500, 3300050, 500450, 3300050),
            50,
        ),
    ],
)
def test_K07_06_K18_03_shared_position_tie_order_and_non_vertex(
    tmp_path, kind, positions, expected, metres
):
    app = Service(Project(tmp_path / "同距.smartapp"))
    chat = app.db.create()
    start = run(app, chat, NEAR, [layer("水源", kind, positions), files()[1]])
    assert start["current"]
    result = run(app, chat, "地块0离水源多远")
    entry = result["entries"][-1]
    assert entry["parcelLookup"]["row"]["distance"] == metres
    assert entry["parcelLookup"]["segment"] == expected
    if expected["ties"] > 1:
        assert "并列" in entry["answer"] and "2" in entry["answer"] and entry["notices"]
    else:
        assert "并列" not in entry["answer"]


@pytest.mark.parametrize("problem", ["missing", "shifted", "wrong_record", "non_finite", "wrong_shape"])
def test_K03_02_K07_06_mismatched_saved_distance_is_not_drawn(tmp_path, monkeypatch, problem):
    app, chat, first = mapped(tmp_path / "核对.smartapp")
    record = deepcopy(first)
    if problem == "missing":
        record["water"] = []
    elif problem == "shifted":
        record["water"][0]["coordinates"][0] += 1
    elif problem == "wrong_record":
        record["rows"][0]["distance"] = 499
    elif problem == "non_finite":
        record["water"][0]["coordinates"][1] = float("inf")
    else:
        record["parcels"][0]["geometry"] = record["water"][0]
    monkeypatch.setattr(ProjectRef, "checked_version", lambda *args: (1, record, []))
    reply = parcel(app, chat, parcel_id="0", measurement="distance")
    assert reply.error == "integrity" and not reply.result
