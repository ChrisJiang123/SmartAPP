"""Keep the original table order and validate every feature across input batches."""

import base64
import sqlite3
from contextlib import closing

from sa_data import memory
from sa_data.uncovered import layer
from sa_spec.models import File
from sa_tools.registry import execute
from shapely.geometry import MultiPolygon, box


def parcels(count, *, last=""):
    items = []
    for i in range(count):
        x, y = 500000 + (i % 128) * 2, 3300000 + (i // 128) * 2
        items.append((str(i), MultiPolygon([box(x, y, x + 1, y + 1)])))
    data = layer(4547, items)
    if last:
        with closing(sqlite3.connect(":memory:")) as db:
            db.deserialize(base64.b64decode(data))
            db.execute("UPDATE uncovered SET " + last + " WHERE fid=(SELECT max(fid) FROM uncovered)")
            db.commit()
            data = base64.b64encode(db.serialize()).decode()
    return File(name="片区.gpkg", content=data, gpkg_layer="uncovered", gpkg_id="parcel_id")


def test_K18_03_K01_03_beyond_two_thousand_rows():
    file = parcels(2001)
    raw = file.content
    reply = execute("data.parcel_check", {}, [file])
    assert not reply.error and not reply.result["issues"]
    assert reply.result["layers"][0]["count"] == 2001 and raw == file.content
    assert reply.outcome == "unchanged"
    last = execute("data.parcel_check", {}, [parcels(2001, last="parcel_id='0'")])
    assert last.error == "gpkg_identifier" and "2001" in last.notices[0]
    assert execute("data.parcel_check", {}, [parcels(2001, last="geom=x'00'")]).error == "gpkg_input"


def test_K18_03_K01_03_check_memory_before_geometry(monkeypatch):
    assert memory.available() > 0
    source = parcels(2, last="geom=x'00'")
    monkeypatch.setattr(memory, "available", lambda: 1)
    assert execute("data.check", {}, [source]).outcome == "unchanged"
    assert execute("data.gpkg_catalog", {}, [source]).outcome == "unchanged"
    reply = execute("data.parcel_check", {}, [source])
    assert reply.error == "gpkg_input" and not reply.result
    assert "内存" in reply.notices[0]


def test_K18_03_K01_03_memory_probe_failed(monkeypatch):
    def missing():
        raise OSError()

    monkeypatch.setattr(memory, "available", missing)
    reply = execute("data.parcel_check", {}, [parcels(2)])
    assert reply.error == "gpkg_input" and "内存" in reply.notices[0]
