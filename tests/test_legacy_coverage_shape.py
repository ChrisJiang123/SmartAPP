"""Saved coverage figures must describe the projected face of their own parcel."""

import json
from contextlib import closing

import pytest
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_archive_area_loss import boundary, saved, strip
from test_legacy_buffer_areas import blocked, earlier
from test_parcel_lookup import BUFFER, mapped


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.parcels[1].coverage',json_extract(result,'$.parcels[0].coverage'))",
        "json_set(result,'$.parcels[0].coverage',json_extract(result,'$.parcels[2].geometry'))",
        "json_set(result,'$.parcels[0].coverage',json_extract(result,'$.water[0]'))",
        "json_set(result,'$.parcels[0].coverage.coordinates',json('[[]]'))",
        "json_set(result,'$.parcels[1].coverage',json_extract(result,'$.parcels[1].geometry'))",
    ],
)
def test_K01_05_K07_06_K18_03_bad_coverage_despite_consistent_totals(tmp_path, edit):
    app, key, first = mapped(tmp_path / "旧覆盖面.smartapp", BUFFER)
    assert first["rows"][0]["covered"] == first["rows"][2]["area"] == 10000
    assert 0 < first["rows"][1]["covered"] < 10000
    earlier(app, key, edit)
    blocked(app, key)
    target = ProjectRef(app.db.path, key)
    assert execute("gis.buffer_archive", {}, [], workspace=target).error == "integrity"


def test_K01_05_K07_06_K18_03_coverage_is_a_surface_not_a_vertex_order(tmp_path):
    app, key, first = mapped(tmp_path / "环方向.smartapp", BUFFER)
    earlier(app, key)
    with closing(app.db.connect()) as db, db:
        item = json.loads(db.execute("SELECT result FROM versions WHERE chat=?", (key,)).fetchone()[0])
        item["parcels"][1]["coverage"]["coordinates"][0].reverse()
        db.execute("UPDATE versions SET result=? WHERE chat=?", (json.dumps(item), key))
    current = app.state(key, strict_result=True)["current"]
    assert current["rows"] == first["rows"] and current["parcels"] == item["parcels"]
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error


def test_K01_05_K07_06_K18_03_false_zero_with_balanced_area_totals(tmp_path):
    app, key, first = saved(tmp_path / "半块.smartapp", boundary(strip(9.5, 1, 1)))
    assert first["covered"] == 0.5 and first["remaining"] == 0.5
    earlier(
        app,
        key,
        "json_set(json_remove(result,'$.parcels[0].coverage'),'$.parcels[0].hit',json('false'),"
        "'$.rows[0].covered',0,'$.rows[0].remaining',1,'$.covered',0,'$.remaining',1,"
        "'$.outside',json_extract(result,'$.zoneArea'),'$.mu',0,'$.count',0)",
    )
    blocked(app, key)
