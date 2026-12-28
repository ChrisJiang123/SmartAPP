"""CGCS2000 strip suggestions take their width from the request, never from the input."""

import pytest
from pyproj import CRS
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import layer
from test_lineage import run
from test_six_degree import points


@pytest.mark.parametrize("code", range(4491, 4513))
def test_K02_03_six_degree_suggest_all_registered_strips(code):
    crs = CRS.from_epsg(code)
    w, s, e, n = crs.area_of_use.bounds
    src = points(code, (w + e) / 2, (s + n) / 2)
    cm = next(
        p.value for p in crs.coordinate_operation.params if p.name == "Longitude of natural origin"
    )
    before = [f.model_dump() for f in src]
    r = execute("crs.suggest", {"width": 6}, src)
    assert r.outcome == "unchanged" and r.result == {"count": 1, "sourceCrs": code, "meridian": cm}
    assert before == [f.model_dump() for f in src]


@pytest.mark.parametrize(
    "locations",
    [
        [[114, 30]],
        [[78, 38]],
        [[77.999, 39], [78.001, 39]],
        [[115, 30], [120, 30]],
        [[117, 17]],
        [[117, 30], [117, 51.52]],
        [[134.77, 46]],
        [[112, 30], [116, 30]],
    ],
)
def test_K02_03_never_guess_on_edges_or_split_extent(locations):
    src = [layer("边界", "Point", locations, 4490)]
    r = execute("crs.suggest", {"width": 6}, src)
    assert not r.error and r.result["meridian"] is None
    assert r.result["count"] == len(locations)


def test_K02_03_target_width_preserves_three_default_and_no_datum_fallback():
    outside = execute("crs.suggest", {"width": 6}, points(4490, 134.78, 46))
    assert outside.error == "source_extent" and not outside.result
    f = points()
    assert execute("crs.suggest", {}, f).result["meridian"] == 114
    assert execute("crs.suggest", {"width": 3}, f).result["meridian"] == 114
    assert execute("crs.suggest", {"width": 6}, f).result["meridian"] == 117
    assert execute("crs.suggest", {"width": "6"}, f).error
    assert execute("crs.suggest", {"width": 5}, f).error
    assert (
        execute("crs.suggest", {"width": 6}, [layer("异基准", "Point", [[115, 30]], 4326)]).error
        == "datum"
    )


def test_K02_03_K07_03_six_degree_suggestion_is_a_choice_with_turns(tmp_path):
    path = tmp_path / "选带.smartapp"
    svc = Service(Project(path))
    k = svc.db.create()
    ask = run(svc, k, "换带到六度带，加带号", points(4547))
    msg = ask["entries"][-1]
    assert ask["current"] is None and "六度带" in msg["answer"] and "第 20 带" in msg["answer"]
    assert msg["options"][0] == "中央经线 117°"
    current = run(Service(Project(path)), k, msg["options"][0])["current"]
    assert current["crs"] == 4498 and current["origins"]["width"]["turn"] == 1
    assert current["origins"]["meridian"]["turn"] == 2 and current["origins"]["prefix"]["turn"] == 1


def test_K02_03_six_degree_edge_no_three_degree_answer(tmp_path):
    svc = Service(Project(tmp_path / "边界.smartapp"))
    k = svc.db.create()
    ask = run(svc, k, "转成六度带", points(4490, 114))
    msg = ask["entries"][-1]
    assert "六度带" in msg["answer"] and "三度带" not in msg["answer"]
    assert msg["options"] == ["CGCS2000 经纬度"]
    assert run(svc, k, msg["options"][0])["current"]["crs"] == 4490


@pytest.mark.parametrize("center", range(78, 133, 6))
@pytest.mark.parametrize("first", [4513, 4534])
def test_K02_03_exact_zone_boundary_in_projected_source(center, first):
    code = first + center // 3 - 25
    area = CRS.from_epsg(code).area_of_use
    f = points(code, center, (area.north + area.south) / 2)
    assert execute("crs.suggest", {}, f).result["meridian"] == center
    six = execute("crs.suggest", {"width": 6}, f)
    assert not six.error and six.result["meridian"] is None


@pytest.mark.parametrize("bad", ["第39带", "114度"])
def test_K07_03_invalid_six_degree_answer_can_be_corrected_after_reopen(tmp_path, bad):
    path = tmp_path / "补答.smartapp"
    svc = Service(Project(path))
    k = svc.db.create()
    start = run(svc, k, "转成六度带，加带号", points())
    failed = run(svc, k, bad)
    assert failed["pending"] == start["pending"] and not failed["current"]
    result = run(Service(Project(path)), k, "第20带")["current"]
    assert result["crs"] == 4498
    assert result["origins"]["width"]["turn"] == 1 and result["origins"]["meridian"]["turn"] == 3
