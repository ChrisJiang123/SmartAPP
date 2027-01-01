"""Preserve unusual but observed indices. Reject impossible summaries on reopen."""

from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_layer_binding import history
from test_lineage import run
from test_ndvi import scene


def old_index(project, key, number, edit):
    with closing(project.connect()) as db, db:
        db.execute(
            "UPDATE chats SET entries=json_remove(entries,?) WHERE id=?",
            (f"$[{number - 1}].resultStamp", key),
        )
        db.execute("UPDATE versions SET result=" + edit + " WHERE chat=? AND num=?", (key, number))


def invalid_index(folder, edit):
    db, key = history(folder, "ndvi")
    first = db.raster(key, 1)
    old_index(db, key, 2, edit)
    view = Service(db).state(key, strict_result=True)
    assert view["current"] == {"version": 2, "parent": 1, "unavailable": True}
    assert "撤销" in view["viewWarning"]
    for cmd in ("project.lineage", "project.audit"):
        assert execute(cmd, {}, [], workspace=ProjectRef(db.path, key)).error == "integrity"
    with pytest.raises(Issue, match="integrity"):
        db.raster(key, 2)
    assert db.raster(key, 1) == first


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.stats.mean',90000)",
        "json_set(result,'$.stats.mean',-1)",
        "json_set(result,'$.stats.min',0.7)",
        "json_set(result,'$.stats.max',json('false'))",
        "json_set(result,'$.stats.outside',1)",
        "json_set(result,'$.stats.outside',json('false'))",
        "json_set(result,'$.stats.min',-1.3)",
        "json_set(result,'$.stats.valid',0)",
        "json_set(result,'$.count',3)",
        "json_set(result,'$.width',4)",
        "json_set(result,'$.height',0)",
        "json_set(result,'$.stats.total',5)",
        "json_set(result,'$.stats.windows',0)",
        "json_set(result,'$.pixelArea',-1)",
        "json_set(result,'$.stats.zero',1)",
        "json_remove(result,'$.stats.unstable')",
    ],
)
def test_K01_05_K07_06_K18_03_summary_agrees_with_extrema(tmp_path, edit):
    invalid_index(tmp_path, edit)


@pytest.mark.parametrize(
    ("red", "nir", "expected"), [(9, 11, 0.1), (11, 9, -0.1), (-1, 3, 2), (3, -1, -2)]
)
def test_K01_05_K07_06_K18_03_do_not_clamp_or_drop_rounded_constant_grids(tmp_path, red, nir, expected):
    app = Service(Project(tmp_path / "常数影像.smartapp"))
    key = app.db.create()
    source = scene(red=[[red] * 3], nir=[[nir] * 3])
    original = run(app, key, "求NDVI", [source])["current"]
    stats = original["stats"]
    assert stats["min"] == stats["max"] == expected
    assert stats["mean"] == expected * 3 / 3
    assert stats["outside"] == (3 if abs(expected) > 1 else 0)
    old_index(app.db, key, 1, "json_remove(result,'$.validity','$.pixelReport','$.readback')")
    earlier = app.state(key, strict_result=True)["current"]
    assert earlier["stats"] == stats and "validity" not in earlier
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
