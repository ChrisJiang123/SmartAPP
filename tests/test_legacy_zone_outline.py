"""A balanced saved table also needs a usable projected area on the map."""

import pytest
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_legacy_buffer_areas import blocked, earlier
from test_parcel_lookup import BUFFER, NEAR, mapped


@pytest.mark.parametrize(
    "words,edit",
    [
        (BUFFER, "json_set(result,'$.zone',json_extract(result,'$.parcels[0].geometry'))"),
        (BUFFER, "json_set(result,'$.zone',json_extract(result,'$.water[0]'))"),
        (BUFFER, "json_set(result,'$.zone.coordinates',json('[]'))"),
        (BUFFER, "json_remove(result,'$.zone')"),
        (NEAR, "json_remove(result,'$.zone')"),
        (NEAR, "json_set(result,'$.zone',json_extract(result,'$.water[0]'))"),
        (NEAR, "json_set(result,'$.zone.coordinates',null)"),
    ],
)
def test_K01_05_K07_06_K18_03_missing_or_inconsistent_projected_zone(tmp_path, words, edit):
    app, key, _ = mapped(tmp_path / "旧范围.smartapp", words)
    earlier(app, key, edit)
    blocked(app, key)
    if words == BUFFER:
        target = ProjectRef(app.db.path, key)
        assert execute("gis.buffer_archive", {}, [], workspace=target).error == "integrity"


@pytest.mark.parametrize("words", [NEAR, BUFFER])
def test_K01_05_K07_06_K18_03_disconnected_parts_of_an_old_zone(tmp_path, words):
    from sa_agent.work import Service
    from sa_tools.project import Project
    from test_gis import box, layer
    from test_lineage import run

    app = Service(Project(tmp_path / "分离范围.smartapp"))
    key = app.db.create()
    sites = layer("水源", "Point", [[500000, 3300000], [504000, 3300000]])
    parcels = layer("地块", "Polygon", [box(500100), box(504100)])
    first = run(app, key, words, [sites, parcels])["current"]
    assert first["zone"]["type"] == "MultiPolygon" and first["count"] == 2
    earlier(app, key)
    assert app.state(key, strict_result=True)["current"] == first
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
