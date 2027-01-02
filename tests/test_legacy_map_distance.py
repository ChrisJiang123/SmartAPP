"""An in-range legacy distance can still disagree with the projected parcel outline."""

import pytest
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_legacy_buffer_areas import blocked, earlier
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, mapped, parcel


@pytest.mark.parametrize(
    "words,edit",
    [
        (NEAR, "json_set(result,'$.rows[0].distance',499)"),
        (NEAR, "json_set(result,'$.rows[0].distance',0)"),
        (BUFFER, "json_set(result,'$.rows[0].distance',0)"),
        (BUFFER, "json_set(result,'$.rows[2].distance',899)"),
        (NEAR, "json_set(result,'$.water[0].coordinates[0]',500001)"),
        (BUFFER, "json_set(result,'$.parcels[0].geometry',null)"),
        (NEAR, "json_remove(result,'$.water[0]')"),
    ],
)
def test_K01_05_K07_06_K18_03_do_not_show_an_in_range_wrong_distance(tmp_path, words, edit):
    app, key, _ = mapped(tmp_path / "图表不符.smartapp", words)
    earlier(app, key, edit)
    blocked(app, key)
    target = ProjectRef(app.db.path, key)
    if words == BUFFER:
        assert execute("gis.buffer_archive", {}, [], workspace=target).error == "integrity"
    for measurement in ({}, {"measurement": "distance"}):
        assert parcel(app, key, parcel_id="0", **measurement).error == "integrity"
    entry = run(app, key, "地块0在哪")["entries"][-1]
    assert "parcelLookup" not in entry and "距离为" not in entry["answer"]


@pytest.mark.parametrize("words", [NEAR, BUFFER, "离水源1000米以内的地块有哪些"])
def test_K01_05_K07_06_K18_03_match_each_distance_by_id(tmp_path, words):
    app, key, first = mapped(tmp_path / "原始距离.smartapp", words, labels=("北", "002", "西  区"))
    earlier(app, key)
    assert app.state(key, strict_result=True)["current"] == first
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
    expected = {"北": 500, "002": 700, "西  区": 900}
    for row in first["rows"]:
        reply = parcel(app, key, parcel_id=row["id"], measurement="distance")
        assert not reply.error and reply.result["row"]["distance"] == expected[row["id"]]
