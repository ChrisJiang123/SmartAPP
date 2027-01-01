"""Before whole-version receipts the archive and its displayed counts were separate."""

from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_change import pair
from test_layer_binding import history
from test_lineage import run


def legacy(db, key, version, edit="result"):
    with closing(db.connect()) as conn, conn:
        conn.execute(
            "UPDATE chats SET entries=json_remove(entries,?) WHERE id=?",
            (f"$[{version - 1}].resultStamp", key),
        )
        conn.execute("UPDATE versions SET result=" + edit + " WHERE num=? AND chat=?", (version, key))


def check_invalid_change(path, edit):
    db, key = history(path, "change")
    first = db.raster(key, 1, archive=True)
    legacy(db, key, 2, edit)
    view = Service(db).state(key, strict_result=True)
    assert view["current"] == {"version": 2, "parent": 1, "unavailable": True}
    assert "撤销" in view["viewWarning"]
    ref = ProjectRef(db.path, key)
    for cmd in ("project.lineage", "project.audit"):
        assert execute(cmd, {}, [], workspace=ref).error == "integrity"
    with pytest.raises(Issue, match="integrity"):
        db.raster(key, 2, archive=True)
    assert db.raster(key, 1, archive=True) == first


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.stats.stable',90000)",
        "json_set(result,'$.stats.changed',8)",
        "json_set(result,'$.stats.decrease',-1)",
        "json_set(result,'$.stats.increase',json('true'))",
        "json_set(result,'$.stats.beforeInvalid',0)",
        "json_remove(result,'$.stats.afterInvalid')",
        "json_set(result,'$.stats.bothInvalid',0)",
        "json_set(result,'$.stats.invalid',8)",
        "json_set(result,'$.stats.valid',0)",
        "json_set(result,'$.stats.area',30)",
        "json_set(result,'$.stats.pixelArea',1)",
        "json_set(result,'$.count',2)",
        "json_set(result,'$.width',8)",
        "json_set(result,'$.height',0)",
        "json_set(result,'$.width',json('true'))",
        "json_set(result,'$.height',1e307)",
        "json_set(result,'$.stats.windows',0)",
    ],
)
def test_K01_05_K07_06_K18_03_grid_counts_must_agree(tmp_path, edit):
    check_invalid_change(tmp_path, edit)


@pytest.mark.parametrize(("limit", "changed", "stable"), [(4, 3, 2), (5, 2, 3), (6, 0, 5)])
def test_K01_05_K07_06_K18_03_grid_before_tables_and_rates(tmp_path, limit, changed, stable):
    service = Service(Project(tmp_path / "最早的变化图.smartapp"))
    key = service.db.create()
    first = run(service, key, f"比较两期影像，第1波段，阈值{limit}", pair())["current"]
    assert first["stats"]["stable"] == stable
    assert first["stats"]["valid"] == 5 and first["stats"]["invalid"] == 3
    assert first["count"] == changed and first["stats"]["area"] == changed * 100
    original = service.db.raster(key, 1, archive=True)
    legacy(
        service.db,
        key,
        1,
        "json_remove(result,'$.metrics','$.rates','$.validity','$.readback')",
    )
    earlier = service.state(key, strict_result=True)["current"]
    assert earlier["stats"] == first["stats"] and "rates" not in earlier
    assert service.db.raster(key, 1, archive=True) == original
    assert not execute("project.audit", {}, [], workspace=ProjectRef(service.db.path, key)).error
