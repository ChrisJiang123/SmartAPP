"""Archived parcel-difference phrases must specify an output without guessing the format."""

import base64
import io
from zipfile import ZipFile

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_declared_buffer import school
from test_lineage import run
from test_uncovered import inspect

BASE = "学校周边 10 米做缓冲区，按地块统计未覆盖面积。"
GOALS = (
    "学校周边 10 米做缓冲区，按地块统计未覆盖面积，并导出地块未覆盖面图层。",
    "做 10 米缓冲区并输出未覆盖面 GeoPackage",
    "半径十米，按地块生成未覆盖面图层",
)
BLOCKED = (
    "不导出未覆盖面图层",
    "只导出未覆盖面",
    "导出未覆盖面为 GeoJSON",
    "导出未覆盖面 SHP",
    "导出完全未覆盖地块图层",
    "只导出完全未覆盖地块",
    "导出未覆盖面图层，保存为 GeoJSON",
    "导出未覆盖面图层，输出未覆盖面边界线",
    "导出地块外缓冲面图层",
    "导出未覆盖面边界线",
    "导出未覆盖面图层并按街道汇总",
)


@pytest.mark.parametrize("text", [BASE, *GOALS])
def test_K18_02_K18_03_K18_04_uncovered_table_and_optional_layer(tmp_path, text):
    path = tmp_path / "地块差集.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, text, school())
    value = state["current"]
    assert value and value["analysis"] == "buffer" and value["query"]["radius"] == 10
    assert value["origins"]["radius"]["quote"] == ("十米" if "十米" in text else "10 米")
    assert value["query"]["export_uncovered"] == (text != BASE)
    assert bool(value.get("gpkgId")) == (text != BASE) and value["remaining"] > 0
    if text != BASE:
        evidence = value["origins"]["export_uncovered"]
        assert (
            evidence["source"] == "user" and evidence["quote"] in text and "未覆盖" in evidence["quote"]
        )
    app = Service(Project(path))
    reply = execute("gis.buffer_archive", {}, [], workspace=ProjectRef(app.db.path, key))
    assert not reply.error
    with ZipFile(io.BytesIO(base64.b64decode(reply.result["archive"]))) as package:
        assert set(package.namelist()) == {"coverage.gpkg", "parcels.csv"} | (
            {"uncovered.gpkg"} if text != BASE else set()
        )
        if text != BASE:
            assert inspect(package.read("uncovered.gpkg"))[0][-1] == pytest.approx(value["remaining"])
    assert app.state(key)["current"] == value


@pytest.mark.parametrize(
    "suffix",
    [*BLOCKED, "生成未覆盖面图层并导出覆盖面", "导出未覆盖面积", "输出未覆盖面 GeoPackage 和 SHP"],
)
def test_K18_03_K07_03_no_extra_format_or_unrequested_geometry(suffix):
    with pytest.raises(Issue):
        parse("学校周边10米缓冲区，" + suffix, None, True)
