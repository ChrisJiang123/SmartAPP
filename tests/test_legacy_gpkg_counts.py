"""A saved export counts parcels with geometry, never polygon parts."""

import pytest
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_archive_area_loss import saved
from test_legacy_buffer_areas import blocked, earlier
from test_lineage import run
from test_parcel_lookup import BUFFER, mapped
from test_uncovered import dataset, inspect


@pytest.mark.parametrize(
    "command,edit",
    [
        ("导出覆盖面", "json_set(result,'$.coverageCount',9999)"),
        ("导出未覆盖面", "json_set(result,'$.uncoveredCount',9999)"),
        ("导出覆盖面", "json_set(result,'$.uncoveredCount',2)"),
        ("导出未覆盖面", "json_set(result,'$.coverageCount',2)"),
        ("导出未覆盖面", "json_set(result,'$.uncoveredCount','2')"),
        ("导出覆盖面", "json_set(result,'$.coverageCount',2.0)"),
        ("导出覆盖面", "json_remove(result,'$.coverageCount')"),
        ("导出未覆盖面", "json_remove(result,'$.uncoveredCount')"),
        ("导出未覆盖面", "json_set(result,'$.query.export_coverage',json('true'))"),
        ("导出覆盖面", "json_set(result,'$.query.export_coverage',1)"),
        ("导出未覆盖面", "json_remove(result,'$.query.export_uncovered')"),
    ],
)
def test_K01_05_K07_06_K18_03_contradictory_export_declaration(tmp_path, command, edit):
    app, key, _ = mapped(tmp_path / "导出清单.smartapp", BUFFER)
    original = run(app, key, command)["current"]
    assert original.get("coverageCount", original.get("uncoveredCount")) == 2
    earlier(app, key, edit, number=2)
    blocked(app, key, number=2)


@pytest.mark.parametrize(
    "edit", ["json_set(result,'$.coverageCount',2)", "json_set(result,'$.uncoveredCount',2)"]
)
def test_K01_05_K07_06_K18_03_no_count_without_a_file(tmp_path, edit):
    app, key, _ = mapped(tmp_path / "无单独图层.smartapp", BUFFER)
    earlier(app, key, edit)
    blocked(app, key)


@pytest.mark.parametrize("radius,count", [(10, 1), (50, 0), (60, 0)])
def test_K01_05_K07_06_K18_03_count_a_split_parcel_once(tmp_path, radius, count):
    app, key, _ = saved(tmp_path / "一块两片.smartapp", dataset(), radius)
    original = run(app, key, "导出未覆盖面")["current"]
    earlier(app, key, number=2)
    assert app.state(key, strict_result=True)["current"] == original
    assert len(inspect(app.db.uncovered(key, 2))) == original["uncoveredCount"] == count
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
    earlier(app, key, "json_set(result,'$.uncoveredCount',json('false'))", number=2)
    blocked(app, key, number=2)


@pytest.mark.parametrize("radius,count", [(500, 0), (800, 2), (1100, 3)])
def test_K01_05_K07_06_K18_03_tangency_is_not_an_exported_face(tmp_path, radius, count):
    app, key, _ = mapped(tmp_path / "覆盖数量.smartapp", f"半径{radius}米缓冲区")
    original = run(app, key, "导出覆盖面")["current"]
    earlier(app, key, number=2)
    assert app.state(key, strict_result=True)["current"] == original
    assert original["coverageCount"] == count
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
