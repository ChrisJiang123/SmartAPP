"""Reopen identical parcel records with independent GeoPackage and WKB byte order."""

import base64
import sqlite3
import struct
from contextlib import closing

import pytest
import shapely as sh
from sa_tools.project import fingerprint
from sa_tools.registry import execute
from test_gis import Q
from test_gpkg_parcels import inputs


def sample(header, little, xy):
    data = inputs()
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(base64.b64decode(data[1].content))
        rows = db.execute("SELECT fid,geom FROM uncovered ORDER BY fid DESC").fetchall()
        for fid, body in rows:
            geom = sh.from_wkb(body[40:])
            w, s, e, n = geom.bounds
            flags = int(header == "<") + 2 * xy
            gp = b"GP" + bytes([0, flags]) + struct.pack(header + "i", 4547)
            if xy:
                gp += struct.pack(header + "4d", w, e, s, n)
            db.execute(
                "UPDATE uncovered SET geom=? WHERE fid=?", (gp + sh.to_wkb(geom, byte_order=little), fid)
            )
        db.commit()
        data[1].content = base64.b64encode(db.serialize()).decode()
    return data


@pytest.mark.parametrize("header", ["<", ">"])
@pytest.mark.parametrize("little", [0, 1])
@pytest.mark.parametrize("xy", [0, 1])
def test_K01_04_K18_03_binary_without_envelope(header, little, xy):
    files = sample(header, little, xy)
    before = fingerprint(files)
    checked = execute("data.check", {}, files[1:])
    assert not checked.error
    for name in ("gis.near", "gis.buffer"):
        actual = execute(name, Q, files)
        original = execute(name, Q, inputs())
        assert actual.outcome == original.outcome == "changed"
        assert actual.result["rows"] == original.result["rows"]
        assert actual.result["parcels"] == original.result["parcels"]
        assert [r["id"] for r in actual.result["rows"]] == ["001", "002"]
    assert fingerprint(files) == before
