"""Use the same registered, metadata-only catalogue as the command line."""

import pytest
from sa_agent import work
from sa_tools.project import Project
from sa_tools.registry import execute
from test_geopackage import package
from test_lineage import run
from test_projection import points


@pytest.mark.parametrize(
    "words,params",
    [
        ("查看 GeoPackage 图层", {}),
        ("请列出 GPKG 图层目录，源 EPSG:4547", {"source": 4547}),
        ("核对 GeoPackage 的图层，坐标系 EPSG：4548", {"source": 4548}),
        ("检查 GPKG 图层目录", {}),
    ],
)
def test_K18_02_directory_matches_cli(tmp_path, monkeypatch, words, params):
    app = work.Service(Project(tmp_path / "项目.smartapp"))
    k = app.db.create()
    calls = []

    def trace(name, q, files, *args, **kwargs):
        calls.append((name, q))
        return execute(name, q, files, *args, **kwargs)

    monkeypatch.setattr(work, "execute", trace)
    doc = package("UPDATE uncovered SET geom=x'01',parcel_id='hidden';")
    state = run(app, k, words, [doc])
    assert calls == [("data.gpkg_catalog", params)]
    expected = execute("data.gpkg_catalog", params, [doc])
    entry = state["entries"][-1]
    assert state["pending"] and not state["current"]
    assert "hidden" not in str(entry) and "未读取" in entry["answer"]
    assert entry["answer"] == expected.result["summary"]
    assert entry["notices"] == expected.notices
    assert ("4548" in str(entry["notices"])) == (params.get("source") == 4548)
    assert run(app, k, "列出GPKG图层")["pending"] == state["pending"]
    assert calls[-1] == ("data.gpkg_catalog", {})


@pytest.mark.parametrize(
    "extra", ["，源EPSG:45 47", "，源EPSG:4547或4548", "，源EPSG:4547，EPSG:4526", "，并转成经纬度"]
)
def test_K18_02_unresolved_source_never_projects(tmp_path, extra):
    app = work.Service(Project(tmp_path / "项目.smartapp"))
    state = run(app, app.db.create(), "查看GeoPackage图层" + extra, [package()])
    assert not state["current"] and "个矢量图层" not in state["entries"][-1]["answer"]


def test_K18_02_catalog_rejects_other_formats(tmp_path):
    app = work.Service(Project(tmp_path / "项目.smartapp"))
    state = run(app, app.db.create(), "查看GPKG图层", points())
    assert not state["current"]
    assert "个要素" not in state["entries"][-1]["answer"] and state["entries"][-1]["answer"]
