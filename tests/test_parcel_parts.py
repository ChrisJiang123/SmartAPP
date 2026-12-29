"""Multipart parcels can lose an entire hole or island without changing total area."""

import base64
import sqlite3
import struct
from contextlib import closing

import pytest
import shapely as sh
from sa_data.geopackage import verify_uncovered
from sa_data.uncovered import layer
from sa_spec.models import File, Issue
from sa_tools.registry import execute
from test_gis import Q
from test_gis import layer as geojson


def ring(w, s, size):
    e, n = w + size, s + size
    return f"({w} {s},{e} {s},{e} {n},{w} {n},{w} {s})"


def example(fault="", *, big=False, coverage=True):
    small = ring(500380, 3320400, 20)
    shell = ring(500415, 3320400, 40)
    hole = ring(500425, 3320410, 10)
    island = ring(500465, 3320400, 10)
    parts = [f"({shell},{hole})", f"({island})"]
    records = [
        ("P1", sh.from_wkt(f"MULTIPOLYGON (({small}))")),
        ("sensitive-row-label", sh.from_wkt(f"MULTIPOLYGON ({','.join(parts)})")),
    ]
    raw = base64.b64decode(layer(4547, records, coverage=coverage))
    if fault == "hole":
        parts[0] = f"({shell},{hole},EMPTY)"
    if fault == "inner":
        parts[1] = f"({island},EMPTY)"
    if fault in ("first", "middle", "last"):
        parts.insert(("first", "middle", "last").index(fault), "EMPTY")
    if fault == "compensated":
        parts = [f"({shell})"]
    if fault == "moved":
        parts[1] = f"({ring(500485, 3320400, 10)})"
    shape = sh.from_wkt(f"MULTIPOLYGON ({','.join(parts)})")
    assert shape.is_valid and shape.area == records[1][1].area == 1600
    if fault:
        w, s, e, n = shape.bounds
        order = ">" if big else "<"
        blob = (
            b"GP\x00"
            + bytes([2 if big else 3])
            + struct.pack(order + "i4d", 4547, w, e, s, n)
            + sh.to_wkb(shape, byte_order=0 if big else 1)
        )
        if fault == "open":
            blob = blob[:-16] + blob[-48:-40] + blob[-8:]
        with closing(sqlite3.connect(":memory:")) as db:
            db.deserialize(raw)
            table = "coverage" if coverage else "uncovered"
            db.execute(f"UPDATE {table} SET fid=37,geom=? WHERE fid=2", (blob,))
            db.commit()
            raw = db.serialize()
    return raw, records


@pytest.mark.parametrize(
    "fault,tag",
    [
        ("hole", "第 1 个面第 2 个内环"),
        ("inner", "第 2 个面第 1 个内环"),
        ("first", "第 1 个面"),
        ("middle", "第 2 个面"),
        ("last", "第 3 个面"),
        ("open", "无法解析面几何"),
    ],
)
@pytest.mark.parametrize("big", [False, True])
def test_K18_03_K01_03_name_the_incomplete_part_in_primary_key_order(fault, tag, big):
    raw, _ = example(fault, big=big)
    f = File(
        name="地块.gpkg",
        content=base64.b64encode(raw).decode(),
        gpkg_layer="coverage",
        gpkg_id="parcel_id",
    )
    assert execute("data.gpkg_catalog", {}, [f]).error is None
    sites = geojson("学校", "Point", [[500400, 3320400]])
    for command, parameters, docs in [("data.parcel_check", {}, [f]), ("gis.buffer", Q, [sites, f])]:
        reply = execute(command, parameters, docs)
        assert reply.error == "gpkg_input", reply
        note = "".join(reply.notices)
        assert "主键" in note and "第 2 行" in note and tag in note
        assert "sensitive-row-label" not in str(reply)
    assert base64.b64decode(f.content) == raw


@pytest.mark.parametrize("coverage", [False, True])
@pytest.mark.parametrize("fault", ["middle", "inner", "compensated", "moved"])
def test_K18_03_area_alone_cannot_establish_delivery(coverage, fault):
    original, records = example(coverage=coverage)
    verify_uncovered(original, 4547, records, coverage)
    damaged, _ = example(fault, coverage=coverage)
    with pytest.raises(Issue, match="gpkg"):
        verify_uncovered(damaged, 4547, records, coverage)
