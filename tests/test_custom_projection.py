"""Independent point references for explicit CGCS2000 local three-degree grids."""

import json

import pytest
from pyproj import CRS, Transformer
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_cli import invoke
from test_gis import layer
from test_lineage import run
from test_projection import points

Q = {"central": 114.25, "false_east": 700000.0, "false_north": -1200.0}
REQUEST = "转成 CGCS2000 自定义三度带，中央经线 114.25 度，东加常数 700000 米，北加常数 -1200 米"


def test_K02_03_custom_matches_registered_definition_without_claiming_an_epsg():
    for central in (105, 114, 117, 120):
        source = layer("点表", "Point", [[central + 0.2, 30], [central, 30.5]], 4490)
        args = Q | {"central": central, "false_east": 500000.0, "false_north": 0.0}
        report = execute("crs.custom", args, [source])
        assert not report.error
        data = report.result
        assert data["crs"] is None and data["sourceCrs"] == 4490
        assert data["roundtripMm"] < 0.1
        epsg = 4534 + central // 3 - 25
        ref = Transformer.from_crs(4490, epsg, always_xy=True)
        for row, lon, lat in zip(data["rows"], [central + 0.2, central], [30, 30.5], strict=True):
            e, n = ref.transform(lon, lat)
            assert abs(row["east"] - e) < 0.0001 and abs(row["north"] - n) < 0.0001


def test_K02_01_K03_06_custom_matches_proj_cli_and_wkt(tmp_path):
    doc = points()[0]
    data = execute("crs.custom", Q, [doc]).result
    target = CRS.from_wkt(data["customWkt"])
    assert target.geodetic_crs.to_epsg() == 4490
    projection = Transformer.from_pipeline(
        "+proj=tmerc +lat_0=0 +lon_0=114.25 +k=1 +x_0=700000 +y_0=-1200 +ellps=GRS80"
    )
    for row, lon, lat in zip(data["rows"], [114, 114.05], [30, 30.08], strict=True):
        e, n = projection.transform(lon, lat)
        assert abs(row["east"] - e) < 0.0001 and abs(row["north"] - n) < 0.0001
    f = tmp_path / doc.name
    f.write_text(doc.content, encoding="utf-8")
    status, reply = invoke("crs.custom", "--params", json.dumps(Q), "--input", str(f))
    assert status == 0 and reply["results"][0]["result"]["rows"] == data["rows"]


@pytest.mark.parametrize(
    "change",
    [
        {"central": 117.0},
        {"central": 1140.0},
        {"false_north": None},
        {"false_east": True},
        {"height": 300},
    ],
)
def test_K02_02_invalid_local_grid_cannot_produce_coordinates(change):
    report = execute("crs.custom", Q | change, points())
    assert report.error and report.outcome == "projectUnchanged" and not report.result
    assert execute("crs.custom", Q, points(4326)).error == "datum"


def test_K07_03_custom_grid_revision_lineage_and_undo(tmp_path):
    path = tmp_path / "自定义.smartapp"
    svc = Service(Project(path))
    key = svc.db.create()
    state = run(svc, key, REQUEST, points())
    first = state["current"]
    assert first["crs"] is None and first["origins"]["central"]["turn"] == 1
    assert first["origins"]["false_north"]["source"] == "user"
    svc = Service(Project(path))
    state = run(svc, key, "东加常数改为710000米")
    second = state["current"]
    assert state["before"] is None
    assert second["origins"]["false_east"]["turn"] == 2
    assert second["origins"]["central"]["turn"] == 1
    assert second["rows"][0]["east"] - first["rows"][0]["east"] == pytest.approx(10000)
    third = run(svc, key, "标题改成独立测区")["current"]
    assert third["rows"] == second["rows"]
    history = run(svc, key, "查看来源")["entries"][-1]["lineage"]
    assert history[0]["command"] == "crs.custom" and history[0]["crs"] is None
    assert history[0]["params"]["central"] == 114.25
    assert run(svc, key, "撤销")["current"] == second
    assert run(svc, key, "撤销")["current"] == first


@pytest.mark.parametrize(
    "phrase",
    [
        "转成2000自定义三度带，中央经线114度",
        REQUEST.replace("700000", "70 0000"),
        REQUEST + "，抵偿面300米",
        REQUEST + "，加带号",
        "北加常数改为100米",
    ],
)
def test_K02_01_never_supplies_missing_parameters_or_discards_words(phrase, tmp_path):
    svc = Service(Project(tmp_path / "拦截.smartapp"))
    k = svc.db.create()
    answer = run(svc, k, phrase, points())
    assert not answer["current"]
    assert "加常数" in answer["entries"][-1]["answer"] or "抵偿" in answer["entries"][-1]["answer"]


def test_K02_02_outside_grid_or_datum():
    doc = layer("测点", "Point", [[114, 30], [116, 30]], 4490)
    assert execute("crs.custom", Q, [doc]).error == "custom_extent"
    doc = layer("测点", "Point", [[114, 5]], 4490)
    assert execute("crs.custom", Q, [doc]).error == "source_extent"


@pytest.mark.parametrize("axis", ["false_east", "false_north"])
def test_K02_03_excessive_offset_loses_precision(axis):
    report = execute("crs.custom", Q | {axis: 1e16}, points())
    assert report.error == "custom_precision" and not report.result


def test_K02_03_local_from_registered_plane():
    src = execute("crs.project", {"title": "测区", "meridian": 114, "prefix": True}, points()).result
    file = layer("测点", "Point", [[r["east"], r["north"]] for r in src["rows"]], 4526)
    report = execute("crs.custom", Q, [file])
    assert not report.error and report.result["roundtripMm"] < 0.1
    expected = execute("crs.custom", Q, points()).result["rows"]
    for actual, row in zip(report.result["rows"], expected, strict=True):
        for role in ("east", "north"):
            assert abs(actual[role] - row[role]) < 0.0001
