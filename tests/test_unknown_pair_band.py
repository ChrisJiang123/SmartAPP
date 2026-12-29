"""Check grids before requesting a missing band. Never silently choose the first layer."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_change import pair
from test_lineage import run
from test_pair_grid import misaligned
from test_raster_memory import plane
from test_zonal import parcels


def test_K07_03_K18_03_grid_only_reads_neither_pixels_nor_calibration(monkeypatch):
    def denied(*a, **kw):
        pytest.fail("band-specific work before user chose a layer")

    for name in ["calibration", "read_band"]:
        monkeypatch.setattr("sa_data.change." + name, denied)
    images = [plane(17, 11, 3), plane(17, 11, 9, 1)]
    steps = []
    result = execute("rs.check_pair", {"grid_only": True}, images, steps.append)
    assert not result.error and result.outcome == "unchanged" and steps == [0, 1]
    assert result.result["counts"] == [3, 9] and result.result["crs"] == 4547
    assert result.result["width"] == 17 and result.result["height"] == 11
    assert [row["name"] for row in result.result["inputs"]] == [f.name for f in images]
    assert not {"band", "scale", "offset", "bandMetadata"} & result.result.keys()
    assert "定标" in result.result["summary"]
    assert "grid_only" in describe("rs.check_pair")["schema"]["properties"]


@pytest.mark.parametrize(
    "params",
    [{}, {"band": None}, {"grid_only": False}, {"grid_only": 1}, {"grid_only": True, "band": 1}],
)
def test_K03_01_K18_03_no_implicit_inspection_mode(params):
    assert execute("rs.check_pair", params, pair()).error == "params"


@pytest.mark.parametrize("zoned", [True, False])
@pytest.mark.parametrize("suffix", ["", "，阈值5"])
def test_K07_03_K18_03_check_pair_before_asking_for_band(tmp_path, zoned, suffix):
    app = Service(Project(tmp_path / "波段.smartapp"))
    words = "比较两期影像" + suffix + ("，按地块统计变化面积" if zoned else "")
    areas = [parcels([(0, -10, 10, 0)])] if zoned else []
    bad = run(app, app.db.create(), words, [*misaligned(), *areas])
    row = bad["entries"][-1]
    assert not bad["current"] and not row.get("pairPending")
    assert row["problems"] == execute("rs.check_pair", {"band": 1}, misaligned()).notices
    k = app.db.create()
    initial = run(app, k, words, [plane(12, 9, 3), plane(12, 9, 7, 2), *areas])
    row = initial["entries"][-1]
    assert initial["pending"] and not initial["current"]
    assert "前期有 3 层" in row["answer"] and "后期有 7 层" in row["answer"]
    assert "波段" in row["answer"] and "？" in row["answer"]
    assert "band" not in row["pairPending"]
    assert len(row["steps"]) == 2 and "层数" in row["steps"][1]
    state = run(app, k, "第2层")
    if not suffix:
        state = run(app, k, "阈值5")
    if zoned:
        state = run(app, k, "地块源 EPSG:4547")
    assert state["current"]["origins"]["band"]["turn"] == 2
    assert state["current"]["query"]["band"] == 2
