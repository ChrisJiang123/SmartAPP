"""Legacy parcel tables must balance before display, query or export."""

from contextlib import closing

import pytest
from sa_spec.models import Issue
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_archive_area_loss import boundary, saved, strip
from test_parcel_lookup import BUFFER, mapped, parcel


def earlier(app, key, edit="result", number=1):
    with closing(app.db.connect()) as db, db:
        db.execute(
            "UPDATE chats SET entries=json_remove(entries,?) WHERE id=?",
            (f"$[{number - 1}].resultStamp", key),
        )
        db.execute("UPDATE versions SET result=" + edit + " WHERE chat=? AND num=?", (key, number))


def blocked(app, key, number=1):
    target = ProjectRef(app.db.path, key)
    current = app.state(key, strict_result=True)
    assert current["current"] == {"version": number, "parent": number - 1, "unavailable": True}
    assert current["before"] is None and "撤销" in current["viewWarning"]
    with pytest.raises(Issue, match="integrity"):
        app.db.read(key, number, review=True)
    for cmd in ("project.audit", "project.lineage"):
        assert execute(cmd, {}, [], workspace=target).error == "integrity"
    reply = parcel(app, key, parcel_id="0", measurement="remaining")
    assert reply.error == "integrity" and not reply.result


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.rows[0].remaining',123456789)",
        "json_set(result,'$.rows[0].area',0)",
        "json_set(result,'$.rows[0].distance',-1)",
        "json_set(result,'$.covered',0)",
        "json_set(result,'$.remaining',0)",
        "json_set(result,'$.outside',-1)",
        "json_set(result,'$.zoneArea',0)",
        "json_set(result,'$.rows[0].covered',json('true'))",
        "json_set(result,'$.area',123456789)",
        "json_set(result,'$.rows[0].covered',-1)",
        "json_set(result,'$.rows[0].remaining',-1)",
        "json_set(result,'$.rows[2].area','10000')",
        "json_remove(result,'$.rows[0].covered')",
        "json_set(result,'$.rows[0].area',1e308,'$.rows[1].area',1e308)",
    ],
)
def test_K01_05_K07_06_K18_03_invalid_area_ledger_is_not_a_map(tmp_path, edit):
    app, key, _ = mapped(tmp_path / "旧缓冲表.smartapp", BUFFER)
    earlier(app, key, edit)
    blocked(app, key)
    reply = execute("gis.buffer_archive", {}, [], workspace=ProjectRef(app.db.path, key))
    assert reply.error == "integrity" and not reply.result


@pytest.mark.parametrize(
    ("start", "part"),
    [(9, 1), (9.5, 0.5), (10, 0), (10 - 1 / 262144, 1 / 262144), (9 + 1 / 262144, 1 - 1 / 262144)],
)
def test_K01_05_K07_06_K18_03_original_metre_totals_survive(tmp_path, start, part):
    app, key, first = saved(tmp_path / "一平方米.smartapp", boundary(strip(start, 1, 1)))
    earlier(app, key)
    target = ProjectRef(app.db.path, key)
    assert not execute("project.audit", {}, [], workspace=target).error
    assert app.db.read(key, 1, review=True)["current"] == first
    assert first["area"] == 1 and first["covered"] == part and first["remaining"] == 1 - part
    assert not execute("gis.buffer_archive", {}, [], workspace=target).error
    reply = parcel(app, key, parcel_id="0", measurement="remaining")
    assert not reply.error and reply.result["row"]["remaining"] == 1 - part
