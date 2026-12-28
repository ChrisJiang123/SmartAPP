"""Custom point table roles from archive B site_columns, bound only to the current inputs."""

import base64
import hashlib
import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_buffer_guide import layers
from test_cli import invoke
from test_csv_points import table
from test_declared_buffer import school
from test_gis import Q
from test_gpkg_parcels import multiple
from test_lineage import run


def sites(**choices):
    data = table('备注,纵距,测站编码,横距,EPSG\n"保留,原文",3300000,001,500000,4547', **choices)
    data.name = "学校.csv"
    return data


SELECTION = {"site_key": "测站编码", "site_east": "横距", "site_north": "纵距"}


def test_K01_02_K18_03_site_columns_and_cli(tmp_path):
    parcel = school()[1]
    picked = sites(**SELECTION)
    report = execute("gis.buffer", Q, [picked, parcel])
    reference = execute("gis.buffer", Q, school())
    assert report.error is None and report.result["rows"] == reference.result["rows"]
    assert report.result["water"] == reference.result["water"]
    assert any("测站编码" in s and "横距、纵距" in s for s in report.notices)
    assert "保留,原文" not in str(report)
    assert execute("gis.near", Q, [sites(), parcel]).choice["kind"] == "site_key"
    data = tmp_path / picked.name
    data.write_bytes(base64.b64decode(picked.content))
    plot = tmp_path / parcel.name
    plot.write_text(parcel.content, encoding="utf-8")
    args = [
        "gis.buffer",
        "--params",
        json.dumps(Q),
        "--input",
        str(data),
        str(plot),
        "--site-columns",
        *SELECTION.values(),
    ]
    status, result = invoke(*args)
    assert status == 0 and result["results"][0]["result"]["rows"] == reference.result["rows"]
    assert invoke(*args, "--xy-order", "NE", "--dry-run")[0] == 1
    assert data.read_bytes() == base64.b64decode(picked.content)


def test_K07_03_preserve_columns_across_restarts_and_gpkg_choice(tmp_path):
    path = tmp_path / "自选点表.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    source = sites()
    first = run(app, k, "学校周边500米缓冲，面积按公顷显示", [source, multiple()])
    assert first["pending"] and first["entries"][-1]["choiceKind"] == "site_key"
    assert "EPSG" not in first["entries"][-1]["choiceValues"]
    next_entry = run(app, k, "测站编码")["entries"][-1]
    assert next_entry["choiceKind"] == "site_east" and "测站编码" not in next_entry["choiceValues"]
    assert run(app, k, "不存在")["entries"][-1]["options"] == next_entry["options"]
    app = Service(Project(path))
    north = run(app, k, "横距")["entries"][-1]
    assert north["choiceKind"] == "site_north" and "横距" not in north["choiceValues"]
    assert run(app, k, "纵距")["entries"][-1]["choiceKind"] == "gpkg_layer"
    run(app, k, "田块")
    app = Service(Project(path))
    out = run(app, k, "宗地号")["current"]
    assert out["displayArea"] == pytest.approx(2)
    assert out["origins"]["radius"]["turn"] == 1
    assert run(app, k, "改为50米")["current"]["count"] == 1
    files = app.db.lineage(k, 2)[-1]["sources"]
    saved = next(f for f in files if f["name"] == source.name)
    assert saved.items() >= SELECTION.items()
    assert saved["sha256"] == hashlib.sha256(base64.b64decode(source.content)).hexdigest()


@pytest.mark.parametrize(
    "override",
    [
        {"site_key": "横距"},
        {"site_east": "不存在"},
        {"site_north": "EPSG"},
        {"xy_order": "EN"},
    ],
)
def test_K01_03_never_guess_or_alias_columns(override):
    doc = sites(**(SELECTION | override))
    result = execute("gis.buffer", Q, [doc, school()[1]])
    assert result.error and not result.choice and not result.result


def test_K07_03_selected_columns_still_need_source_and_keep_rows_atomic(tmp_path):
    app = Service(Project(tmp_path / "未注明.smartapp"))
    k = app.db.create()
    data = table("采样记录,东距,北距\n甲,500000,3300000")
    run(app, k, "周围500米缓冲", [data, school()[1]])
    for name in ("采样记录", "东距", "北距"):
        last = run(app, k, name)["entries"][-1]
    assert last["choiceKind"] == "source_epsg"
    result = run(app, k, "EPSG:4547")["current"]
    assert result["covered"] == pytest.approx(10000)
    invalid = table(
        "测站编码,横距,纵距,EPSG\nP,500000,3300000,4547\nP,500001,3300100,4547\nX,inf,3300000,4547",
        **SELECTION,
    )
    report = execute("gis.buffer", Q, [invalid, school()[1]])
    assert report.error == "csv_rows" and not report.result
    assert "第 3 行" in report.notices[0] and "第 4 行" in report.notices[1]


def test_K02_02_K07_03_guide_only_after_resolving_site_columns(tmp_path):
    app = Service(Project(tmp_path / "推荐.smartapp"))
    k = app.db.create()
    doc = table("工号,横向,纵向\nA,114.31,30.54")
    doc.name = "学校.csv"
    ask = run(app, k, "学校周边100米缓冲，源 EPSG:4490", [doc, layers()[1]])
    assert ask["entries"][-1]["choiceKind"] == "site_key"
    for answer in ("工号", "横向", "纵向"):
        turn = run(app, k, answer)["entries"][-1]
    assert turn["options"] == ["计算投影 EPSG:4547"]
    result = run(app, k, turn["options"][0])["current"]
    assert result["crs"] == 4547 and result["origins"]["epsg"]["turn"] == 5
    assert result["origins"]["source"]["turn"] == result["origins"]["radius"]["turn"] == 1


def test_K01_03_site_column_preview_and_existing_choice():
    assert execute("data.summary", {}, [sites()]).result["issues"] == ["site_column"]
    assert execute("data.check", {}, [sites()]).choice["kind"] == "site_key"
    chosen = sites(**SELECTION)
    assert not execute("data.summary", {}, [chosen]).result["issues"]
    inspection = execute("data.check", {}, [chosen])
    assert inspection.result["layers"][0]["count"] == 1 and not inspection.result["issues"]
    assert execute("crs.geographic", {"title": "经纬度"}, [chosen]).error == "site_column"


def test_K02_02_site_mapping_respects_axis_and_units():
    raw = "监测号,经度,纬度,EPSG\nA,500000,3300000,4547"
    point = table(raw, site_key="监测号")
    selection = execute("gis.near", Q, [point, school()[1]])
    assert list(selection.choice["options"]) == ["经度"]
    point.site_east, point.site_north = "纬度", "经度"
    assert execute("gis.near", Q, [point, school()[1]]).error == "site_column"
    point.site_east, point.site_north = "经度", "纬度"
    assert execute("gis.near", Q, [point, school()[1]]).error == "csv_units"


def test_K01_03_header_and_source_checks_remain_active():
    for raw in ("点,点,东,北", "点,点 ,东,北", "点,东,北,ＥＰＳＧ,EPSG", "点,,北"):
        result = execute("gis.buffer", Q, [table(raw + "\nA,1,2,3"), school()[1]])
        assert result.error == "csv_header" and not result.choice
    invalid = sites(**SELECTION, source_epsg=4490)
    assert execute("gis.buffer", Q, [invalid, school()[1]]).error == "csv_rows"
    assert execute("gis.near", Q, [sites(), school()[1]]).choice["kind"] == "site_key"
