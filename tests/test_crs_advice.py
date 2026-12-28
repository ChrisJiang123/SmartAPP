import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_csv_points import table
from test_gis import layer
from test_lineage import run


def sample(code=4490, x=114.31, y=30.54):
    return layer("点位", "Point", [[x, y], [x + 0.001, y + 0.001]], code)


@pytest.mark.parametrize(
    "code,x,y,expected",
    [
        (4490, 114.31, 30.54, 4547),
        (4490, 117.2, 31, 4548),
        (4326, 114.31, 30.54, 32650),
        (4326, 151.21, -33.87, 32756),
        (4490, 115.5, 30, None),
        (4326, 114, 30, None),
        (4326, 117, 0, None),
    ],
)
def test_K02_01_K02_02_one_point_layer_one_verified_candidate(code, x, y, expected):
    doc = sample(code, x, y)
    original = doc.content
    reply = execute("crs.recommend", {}, [doc])
    assert not describe("crs.recommend")["modifies"]
    assert reply.outcome == "unchanged" and not reply.error and doc.content == original
    result = reply.result
    assert result["sourceCrs"] == code and result["count"] == 2
    if expected is None:
        assert result["candidate"] is None and "唯一" in result["reason"]
    else:
        assert result["candidate"]["epsg"] == expected
        assert str(expected) in result["reason"]


@pytest.mark.parametrize(
    "words", ["武汉用什么坐标系", "这些点适合哪个投影？", "帮我推荐投影", "这份点表用什么坐标系"]
)
def test_K07_03_place_never_replaces_file_or_original_datum(tmp_path, words):
    app = Service(Project(tmp_path / "选择.smartapp"))
    k = app.db.create()
    ask = run(app, k, words)["entries"][-1]
    assert "点表" in ask["answer"] and "EPSG:" not in ask["answer"]
    prompt = run(app, k, words, [sample(4326, 151.21, -33.87)])
    entry = prompt["entries"][-1]
    assert entry["options"] == ["EPSG:32756"]
    assert prompt["pending"] and not prompt["current"] and "4326" in entry["answer"]
    assert "地名" in entry["answer"] or "点表" in entry["answer"]
    result = run(app, k, entry["options"][0])["current"]
    assert result["crs"] == 32756 and result["origins"]["target"]["turn"] == 3


def test_K07_03_missing_source_after_advice_and_reopen(tmp_path):
    path = tmp_path / "建议.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    doc = table("点号,经度,纬度\nP01,114.31,30.54")
    ask = run(app, key, "武汉用什么坐标系", [doc])
    assert ask["entries"][-1]["choiceKind"] == "source_epsg"
    menu = run(app, key, "4490")["entries"][-1]
    assert menu["options"] == ["EPSG:4547", "EPSG:4526"]
    app = Service(Project(path))
    result = run(app, key, menu["options"][1])["current"]
    assert result["crs"] == 4526 and result["origins"]["sourceCrs"]["turn"] == 2
    assert result["origins"]["prefix"]["turn"] == 3 and result["query"]["prefix"] is True


def test_K03_06_recommend_checks_units_and_cli(tmp_path):
    assert execute("crs.recommend", {}, [sample(4490, 500000, 3300000)]).error == "degrees"
    doc = sample()
    data = json.loads(doc.content)
    del data["crs"]
    doc.content = json.dumps(data)
    assert execute("crs.recommend", {}, [doc]).error == "datum"
    path = tmp_path / "学校.geojson"
    path.write_text(sample().content, encoding="utf-8")
    status, result = invoke("crs.recommend", "--params", "{}", "--input", str(path))
    assert status == 0 and result["results"][0]["result"]["candidate"]["epsg"] == 4547
