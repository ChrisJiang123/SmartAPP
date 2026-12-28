"""Metadata can be stale. Retain the actual polygon and identify affected rows."""

import base64
import sqlite3
import struct
from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import Q, layer
from test_lineage import run
from test_parcel_check import selected


def altered(order="<", coords=(500200, 500250, 3300000, 3300100), sql=""):
    f = selected(sql)
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(base64.b64decode(f.content))
        data = db.execute("SELECT geom FROM uncovered WHERE fid=2").fetchone()[0]
        flags = (1 if order == "<" else 0) | (2 if coords else 0)
        header = struct.pack(order + "2sBBi", b"GP", 0, flags, 4547)
        if coords:
            header += struct.pack(order + "4d", *coords)
        db.execute("UPDATE uncovered SET geom=? WHERE fid=2", (header + data[40:],))
        db.commit()
        f.content = base64.b64encode(db.serialize()).decode()
    return f


@pytest.mark.parametrize("order", ["<", ">"])
@pytest.mark.parametrize(
    "bounds",
    [
        (500200, 500210, 3300000, 3300100),
        (float("nan"), 500300, 3300000, 3300100),
        (500300, 500200, 3300000, 3300100),
    ],
)
def test_K01_03_inconsistent_feature_envelope_is_disclosed(order, bounds):
    f = altered(order, bounds)
    before = f.content
    actual = execute("data.parcel_check", {}, [f])
    assert not actual.error and actual.result["layers"][0]["bounds"] == [
        500000,
        3300000,
        500300,
        3300100,
    ]
    assert any("第 2 行" in note and "包络" in note and "主键" in note for note in actual.notices)
    assert f.content == before
    point = layer("点", "Point", [[500260, 3300050]])
    revised = execute("gis.buffer", Q, [point, f])
    original = execute("gis.buffer", Q, [point, selected()])
    assert revised.result["rows"] == original.result["rows"]
    assert any("包络" in note for note in revised.notices)


@pytest.mark.parametrize(
    "coords", [None, (500200, 500300, 3300000, 3300100), (500000, 500400, 3299000, 3301000)]
)
def test_K01_03_empty_and_containing_feature_envelopes(coords):
    doc = altered(
        ">", coords, sql="UPDATE gpkg_contents SET min_x=NULL,max_x=NULL,min_y=NULL,max_y=NULL"
    )
    report = execute("data.parcel_check", {}, [doc])
    assert not report.error
    assert not any("包络" in n or "超出登记" in n for n in report.notices)


def test_K01_03_catalog_is_read_only_and_reports_differences_after_selection(tmp_path):
    file = altered(coords=None, sql="UPDATE gpkg_contents SET max_x=500270")
    info = execute("data.summary", {}, [file])
    assert "500270" in info.result["summary"] and "未读取要素" in info.result["summary"]
    svc = Service(Project(tmp_path / "范围.smartapp"))
    k = svc.db.create()
    state = run(svc, k, "检查地块", [file])
    entry = state["entries"][-1]
    assert not state["current"] and "超出登记" in entry["answer"]
    assert any("500300" in n for n in entry["notices"])
    assert "001" not in entry["answer"] and "002" not in entry["answer"]
