"""Distinguish a SQLite record budget from the size of the entire dataset."""

import base64
import hashlib
import sqlite3
from contextlib import closing

import pytest
from sa_data import geopackage, memory
from sa_spec.models import File
from sa_tools.registry import execute
from test_gpkg_memory import parcels


def extended(blocks=10):
    source = parcels(3)
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(base64.b64decode(source.content))
        db.execute("CREATE TABLE extra(i INTEGER PRIMARY KEY, sample BLOB)")
        db.executemany("INSERT INTO extra(sample) VALUES(zeroblob(4096))", (() for _ in range(blocks)))
        db.commit()
        data = db.serialize()
    return File(
        name=source.name,
        content=base64.b64encode(data).decode(),
        gpkg_layer=source.gpkg_layer,
        gpkg_id=source.gpkg_id,
    ), data


@pytest.mark.parametrize("blocks", [10, 11, 12])
def test_K18_03_K01_04_more_than_one_block(monkeypatch, blocks):
    item, data = extended(blocks)
    original = item.content
    monkeypatch.setattr(geopackage, "MAX_BLOCK", 16384)
    catalog = execute("data.gpkg_catalog", {}, [item])
    assert not catalog.error and catalog.result["catalog"]["sha256"] == hashlib.sha256(data).hexdigest()
    assert catalog.result["catalog"]["candidates"] == 1
    check = execute("data.parcel_check", {}, [item])
    assert not check.error and check.result["layers"][0]["count"] == 3
    assert original == item.content


@pytest.mark.parametrize("missing", [True, False])
def test_K18_03_K01_03_large_dataset_needs_room_for_sqlite(monkeypatch, missing):
    source, data = extended()

    def available():
        if missing:
            raise OSError
        return 2 * len(data) - 1

    def stop(*args, **kwargs):
        pytest.fail("insufficient memory should block before opening SQLite")

    monkeypatch.setattr(geopackage, "MAX_BLOCK", 16384)
    monkeypatch.setattr(memory, "available", available)
    monkeypatch.setattr(sqlite3, "connect", stop)
    for name in ("data.gpkg_catalog", "data.parcel_check"):
        reply = execute(name, {}, [source])
        assert reply.error == "gpkg_input" and not reply.result
        assert "内存" in reply.notices[0]
        if not missing:
            assert f"{2 * len(data):,}" in reply.notices[0]


def test_K18_03_K01_03_exact_room_for_two_copies(monkeypatch):
    source, data = extended()
    monkeypatch.setattr(geopackage, "MAX_BLOCK", 16384)
    monkeypatch.setattr(memory, "available", lambda: 2 * len(data))
    assert not execute("data.gpkg_catalog", {}, [source]).error
    blocked = execute("data.parcel_check", {}, [source])
    assert blocked.error == "gpkg_input" and "内存" in blocked.notices[0]
