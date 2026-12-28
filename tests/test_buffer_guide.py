import json

import pytest
from sa_agent.work import Service
from sa_crs import guide
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_gis import layer
from test_lineage import run


def layers(code=4490, lon=114.31, lat=30.54):
    ring = [[lon, lat], [lon + 0.001, lat], [lon + 0.001, lat + 0.001], [lon, lat + 0.001], [lon, lat]]
    return [layer("学校", "Point", [[lon, lat]], code), layer("地块", "Polygon", [[ring]], code)]


@pytest.mark.parametrize(
    ("code", "epsg", "east", "north", "term"),
    [
        (4490, 4547, 114.31, 30.54, "中央经线 114°E"),
        (4490, 4548, 117, 30, "中央经线 117°E"),
        (4490, 4546, 111, 30, "中央经线 111°E"),
        (4326, 32650, 114.31, 30.54, "UTM 50N"),
        (4326, 32756, 151.21, -33.87, "UTM 56S"),
        (4326, 32610, -122.3, 47.6, "UTM 10N"),
    ],
)
def test_K18_02_K02_01_registered_candidate(code, epsg, east, north, term):
    data = layers(code, east, north)
    originals = [v.content for v in data]
    reply = execute("gis.buffer_projection", {"source": code, "radius": 100}, data)
    assert reply.outcome == "unchanged" and not describe("gis.buffer_projection")["modifies"]
    assert reply.result["candidate"]["epsg"] == epsg and term in reply.result["candidate"]["label"]
    assert reply.result["sites"] == [east, north, east, north]
    assert [v.content for v in data] == originals


@pytest.mark.parametrize(
    ("source", "bounds"),
    [
        (4490, [115.5, 30, 115.5, 30]),
        (4490, [115.4999, 30, 115.4999, 30]),
        (4490, [114, 45.4499, 114, 45.4499]),
        (4490, [114, 50, 114, 50]),
        (4326, [114, 30, 114, 30]),
        (4326, [-12, 30, -12, 30]),
        (4326, [-9, 84, -9, 84]),
        (4326, [-179.9, 30, 179.9, 30]),
        (4326, [117, -0.1, 117, 0.1]),
        (4326, [117, 85, 117, 85]),
    ],
)
def test_K02_02_boundary_never_suggested(source, bounds):
    out = guide.common(source, bounds, bounds, 100)
    assert out["candidate"] is None and out["reason"]


def test_K02_01_whole_layer_and_padding():
    near = [115.4999, 30, 115.4999, 30]
    centre = [114, 30, 114, 30]
    assert guide.common(4490, near, centre, 1)["candidate"]["epsg"] == 4547
    assert guide.common(4490, near, centre, 100)["candidate"] is None
    assert guide.common(4490, centre, near, 100)["candidate"]["epsg"] == 4547
    assert guide.common(4490, centre, [117, 30, 117, 30], 1)["candidate"] is None
    for edge in [82.5, 88.5, 91.5, 97.5, 106.5, 109.5]:
        for west, east in [(edge, edge), (edge - 0.004, edge + 0.004)]:
            assert (
                guide.common(4490, [west, 35, east, 35], [west, 35, east, 35], 100)["candidate"] is None
            )


def test_K07_03_guide_only_during_required_question(tmp_path):
    path = tmp_path / "学校.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    ask = run(app, k, "学校周边100米缓冲，源 EPSG:4490", layers())
    assert ask["pending"] and not ask["current"]
    turn = ask["entries"][-1]
    assert turn["options"] == ["计算投影 EPSG:4547"]
    assert "候选" in turn["answer"]
    app = Service(Project(path))
    result = run(app, k, turn["options"][0])["current"]
    assert result["crs"] == 4547 and result["projectionGuide"]["candidate"]["epsg"] == 4547
    assert any("实际计算 EPSG:4547" in note for note in result["notices"])
    assert run(app, k, "撤销")["current"] is None


def test_K02_02_no_candidate_on_conflict_or_broken_registration(monkeypatch):
    f = layers()
    assert (
        execute("gis.buffer_projection", {"source": 4326, "radius": 100}, f).error == "source_conflict"
    )
    first = json.loads(f[0].content)
    first["features"][0]["geometry"]["coordinates"] = [1800, 0]
    f[0].content = json.dumps(first)
    assert not execute("gis.buffer_projection", {"source": 4490, "radius": 100}, f).result
    guide._zones.cache_clear()
    monkeypatch.setattr(guide, "query_crs_info", lambda **_: [])
    ans = execute("gis.buffer_projection", {"source": 4490, "radius": 100}, layers())
    assert ans.result["candidate"] is None and "登记" in ans.result["reason"]


def test_K03_06_projection_guide_cli(tmp_path):
    args = []
    for f in layers():
        p = tmp_path / f.name
        p.write_text(f.content, encoding="utf-8")
        args.append(str(p))
    code, data = invoke(
        "gis.buffer_projection",
        "--input",
        *args,
        "--params",
        json.dumps({"source": 4490, "radius": 100}),
    )
    assert code == 0 and data["results"][0]["result"]["candidate"]["epsg"] == 4547


def test_K18_02_unavailable_registry_does_not_override_user(monkeypatch):
    guide._zones.cache_clear()
    monkeypatch.setattr(guide, "query_crs_info", lambda **_: [])
    q = {"source": 4490, "epsg": 4547, "radius": 100, "side": "all", "unit": "m", "title": "登记核对"}
    out = execute("gis.buffer", q, layers())
    assert out.result["crs"] == 4547 and out.result["projectionGuide"]["candidate"] is None
    assert any("实际计算 EPSG:4547" in n and "登记" in n for n in out.notices)


def test_K02_01_preserve_declared_projection():
    params = {
        "source": 4326,
        "epsg": 3857,
        "title": "独立检查",
        "radius": 100,
        "unit": "m",
        "side": "all",
    }
    reply = execute("gis.buffer", params, layers(4326))
    assert reply.result["crs"] == 3857 and reply.result["projectionGuide"]["candidate"]["epsg"] == 32650
    assert any("实际计算 EPSG:3857" in n and "候选 EPSG:32650" in n for n in reply.notices)
