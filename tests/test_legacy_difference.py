"""Legacy exports can record either subtraction or the actual difference area."""

import json
import math
from contextlib import closing

import pytest
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_legacy_buffer_areas import blocked, earlier
from test_lineage import run
from test_parcel_lookup import BUFFER, mapped


def curve(path, radius=800):
    app, key, first = mapped(path, f"半径{radius}米缓冲区")
    exported = run(app, key, "导出未覆盖面")["current"]
    assert exported["version"] == 2 and exported["query"]["export_uncovered"]
    earlier(app, key, number=2)
    return app, key, first, exported


def replace_remaining(app, key, version, value):
    with closing(app.db.connect()) as db, db:
        where = " WHERE chat=? AND num=?"
        raw = db.execute("SELECT result FROM versions" + where, (key, version)).fetchone()[0]
        item = json.loads(raw)
        item["rows"][1]["remaining"] = value
        item["remaining"] = math.fsum(r["remaining"] for r in item["rows"])
        db.execute("UPDATE versions SET result=?" + where, (json.dumps(item), key, version))


@pytest.mark.parametrize("radius", [550, 580, 710, 755, 800, 810, 950, 1000])
def test_K01_05_K07_06_K18_03_legacy_arc_difference(tmp_path, radius):
    app, key, first, exported = curve(tmp_path / "曲线余量.smartapp", radius)
    assert first["covered"] == exported["covered"]
    assert app.state(key, strict_result=True)["current"] == exported
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error


def test_K01_05_K07_06_K18_03_only_the_two_original_numbers(tmp_path):
    app, key, first, exported = curve(tmp_path / "差集与差值.smartapp")
    computed = first["rows"][1]["remaining"]
    geometry = exported["rows"][1]["remaining"]
    assert computed != geometry
    # The first exporter kept the subtraction. Later exports kept the actual area.
    replace_remaining(app, key, 2, computed)
    assert app.db.read(key, 2, review=True)["current"]["rows"][1]["remaining"] == computed
    wrong = math.nextafter(max(computed, geometry), math.inf)
    replace_remaining(app, key, 2, wrong)
    blocked(app, key, number=2)


def test_K01_05_K07_06_K18_03_non_exported_row_keeps_original_rule(tmp_path):
    app, key, _ = mapped(tmp_path / "未导出的曲线余量.smartapp", BUFFER)
    earlier(app, key)
    other, _, _, exported = curve(tmp_path / "另一次导出.smartapp")
    assert other.db.path != app.db.path
    replace_remaining(app, key, 1, exported["rows"][1]["remaining"])
    blocked(app, key)
