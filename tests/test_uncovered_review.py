"""Check the stored binary, including the empty-layer case, before committing a version."""

import base64
import sqlite3
import struct
from contextlib import closing

import pytest
import shapely as sh
from sa_agent.work import Service
from sa_data import uncovered
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import Q
from test_lineage import run
from test_uncovered import dataset


def rewrite(data, operation):
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(data)
        if isinstance(operation, str):
            db.execute(operation)
        else:
            key, geom = db.execute("SELECT fid,geom FROM uncovered").fetchone()
            db.execute("UPDATE uncovered SET geom=? WHERE fid=?", (operation(geom), key))
        db.commit()
        return db.serialize()


def shifted(blob):
    # Translate both halves. Area and part count are unchanged.
    original = sh.from_wkb(blob[40:])
    copy = sh.transform(original, lambda coords: coords + 1)
    w, s, e, n = copy.bounds
    return blob[:8] + struct.pack("<4d", w, e, s, n) + sh.to_wkb(copy)


@pytest.mark.parametrize(
    "operation",
    [
        "UPDATE gpkg_spatial_ref_sys SET definition='broken' WHERE srs_id=4547",
        "UPDATE gpkg_contents SET max_x=max_x+1",
        "UPDATE gpkg_contents SET srs_id=4326",
        "UPDATE gpkg_geometry_columns SET geometry_type_name='POLYGON'",
        "UPDATE gpkg_geometry_columns SET srs_id=4326",
        "UPDATE uncovered SET area_m2=area_m2+1",
        "UPDATE uncovered SET parcel_id='other'",
        "INSERT INTO uncovered(geom,parcel_id,area_m2) SELECT geom,parcel_id,area_m2 FROM uncovered",
        "DELETE FROM uncovered",
        lambda b: b[:4] + struct.pack("<i", 4546) + b[8:],
        lambda b: b[:8] + struct.pack("<d", 0) + b[16:],
        lambda b: b[:16] + struct.pack("<d", 0) + b[24:],
        lambda b: b[:42],
        shifted,
    ],
)
def test_K18_03_reject_changed_export(monkeypatch, operation):
    encode = uncovered.encode_layer
    monkeypatch.setattr(uncovered, "encode_layer", lambda *args: rewrite(encode(*args), operation))
    r = execute("gis.buffer", Q | {"radius": 10, "export_uncovered": True}, dataset())
    assert r.error == "gpkg" and not r.result


def test_K18_03_empty_layer_requires_expected_catalog():
    raw = base64.b64decode(uncovered.layer(4547, []))
    for sql in (
        "UPDATE gpkg_contents SET srs_id=4326",
        "UPDATE gpkg_geometry_columns SET column_name='not_geom'",
        "UPDATE gpkg_contents SET min_x=1,max_x=2,min_y=1,max_y=2",
    ):
        with pytest.raises(Issue, match="gpkg"):
            uncovered.verify_uncovered(rewrite(raw, sql), 4547, [])


def test_K07_03_export_mismatch_keeps_previous_version(tmp_path, monkeypatch):
    svc = Service(Project(tmp_path / "图层.smartapp"))
    k = svc.db.create()
    prior = run(svc, k, "半径10米缓冲区", dataset())["current"]
    encode = uncovered.encode_layer
    monkeypatch.setattr(uncovered, "encode_layer", lambda *args: rewrite(encode(*args), shifted))
    failed = run(svc, k, "导出未覆盖面")
    assert failed["current"] == prior and "未能校验" in failed["entries"][-1]["answer"]


@pytest.mark.parametrize("radius", [500, 800, 1000])
def test_K18_03_remaining_is_measured_on_exported_polygon(radius):
    from sa_tools.registry import sample_files

    result = execute(
        "gis.buffer", Q | {"radius": radius, "export_uncovered": True}, sample_files()
    ).result
    content = base64.b64decode(result["geopackage"])
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(content)
        stored = dict(db.execute("SELECT parcel_id,area_m2 FROM uncovered"))
    assert all(row["remaining"] == row["area"] for row in result["rows"] if not row["covered"])
    assert stored == {row["id"]: row["remaining"] for row in result["rows"] if row["remaining"] > 0}
    assert all(row["remaining"] == 0 for row in result["rows"] if row["id"] not in stored)
