"""Link a recorded parcel area to its observed pixels, even without a version receipt."""

import json
from contextlib import closing

import pytest
from sa_spec.models import Issue
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_parcel_lookup import parcel
from test_zonal_lookup import zone_map


def unstamped(app, key, update):
    with closing(app.db.connect()) as db, db:
        raw = db.execute("SELECT result FROM versions WHERE chat=? AND num=1", (key,)).fetchone()[0]
        data = json.loads(raw)
        update(data["zonal"])
        db.execute("UPDATE chats SET entries=json_remove(entries,'$[0].resultStamp') WHERE id=?", (key,))
        body = json.dumps(data, ensure_ascii=False)
        db.execute("UPDATE versions SET result=? WHERE chat=? AND num=1", (body, key))
    return body


def check_broken(path, update):
    app, key, _ = zone_map(path)
    unstamped(app, key, update)
    lookup = parcel(app, key, parcel_id="5", change_only=True)
    assert lookup.error == "integrity" and not lookup.result
    assert app.state(key, strict_result=True)["current"]["unavailable"]
    with pytest.raises(Issue, match="integrity"):
        app.db.raster(key, 1, archive=True)
    for cmd in ("project.audit", "project.lineage"):
        assert execute(cmd, {}, [], workspace=ProjectRef(app.db.path, key)).error == "integrity"


@pytest.mark.parametrize(
    "index,field,value",
    [
        (5, "area", 999999),
        (5, "area", None),
        (5, "increase", True),
        (5, "changed", 0),
        (5, "status", "no_valid"),
        (5, "changedPercent", 100),
        (5, "validPercent", 0),
        (5, "pixels", 3),
        (5, "shared", 3),
        (5, "extent", "outside"),
        (2, "area", None),
        (2, "valid", 0),
        (2, "pixels", -1),
        (2, "gridPercent", 60),
        (0, "area", 0),
        (0, "valid", True),
        (0, "nodata", 0),
        (4, "status", "observed"),
        (4, "gridArea", 5),
        (4, "parcelArea", 0),
    ],
)
def test_K01_05_K07_06_K18_03_inconsistent_saved_zone_is_not_reported(tmp_path, index, field, value):
    def update(zone):
        zone["rows"][index][field] = value

    check_broken(tmp_path / "分区冲突.smartapp", update)


def test_K01_05_K07_06_K18_03_keep_observed_zero_and_unobserved_apart(tmp_path):
    app, key, original = zone_map(tmp_path / "有效分区.smartapp")
    unstamped(app, key, lambda _: None)
    assert app.state(key, strict_result=True)["current"] == original
    for identifier, value in (("0", None), ("2", 0), ("4", None), ("5", 100)):
        reply = parcel(app, key, parcel_id=identifier, change_only=True)
        assert not reply.error and reply.result["zone"]["area"] == value
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
