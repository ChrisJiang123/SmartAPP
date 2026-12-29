"""A named datum constrains a vector request, but is not a second projection code."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_buffer_guide import layers
from test_declared_buffer import school
from test_gis_origins import proof
from test_lineage import run

GOAL = "学校周边100米缓冲区，按地块统计覆盖面积。"
PAIR = "源 EPSG:4490，计算投影 EPSG:4547"


@pytest.mark.parametrize(
    ("label", "declaration", "source", "target"),
    [
        ("CGCS2000", "EPSG:4547", 4547, 4547),
        ("CGCS2000", PAIR, 4490, 4547),
        ("ＣＧＣＳ ２０００", "计算投影 EPSG:4547，源 EPSG:4490", 4490, 4547),
        ("WGS 84", "源 EPSG:4326，计算投影 EPSG:32650", 4326, 32650),
    ],
)
def test_K02_02_K18_03_datum_label_only_checks_declared_codes(
    tmp_path, label, declaration, source, target
):
    text = label + "，" + declaration + "，" + GOAL
    plan = parse(text, None, True)
    assert plan.action == "buffer" and plan.query == parse(declaration + "，" + GOAL, None, True).query
    app = Service(Project(tmp_path / "基准.smartapp"))
    k = app.db.create()
    inputs = school() if source == 4547 else layers(source)
    result = run(app, k, text, inputs)
    records = proof(result)
    for key, value in [("epsg", target), ("source", source)]:
        assert records[key]["value"] == value
        assert str(value) in records[key]["quote"] and label not in records[key]["quote"]
    assert result["current"]["analysis"] == "buffer"
    assert run(app, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 1


@pytest.mark.parametrize(
    "word",
    [
        "CGCS2000，源 EPSG:4326，计算投影 EPSG:32650",
        "WGS84，EPSG:4547",
        "WGS84，CGCS2000，" + PAIR,
        "CGCS2000，CGCS2000，" + PAIR,
        "CGCS2000，源 EPSG:4490，计算投影 EPSG:32650",
        "CGCS2000，源 EPSG:4490，计算投影 EPSG:999999",
        "CGCS2000，EPSG:4547，换成4548",
        "CGCS2000，EPSG:4547.5",
        "CGCS2000，EPSG:4547，4548",
        "CGCS2000，投影4547",
        "WGS84",
        "CGCS2000",
        "CGCS2000米，" + PAIR,
    ],
)
def test_K02_02_K18_03_never_ignore_conflicting_or_incomplete_declaration(word):
    with pytest.raises(Issue):
        parse(word + "，" + GOAL, None, True)


@pytest.mark.parametrize(
    ("quantity", "expected"), [("4548米", 4548), ("4548.5 m", 4548.5), ("1.25公里", 1250)]
)
def test_K02_02_K18_03_distance_never_becomes_an_epsg(quantity, expected):
    for words in [PAIR + "，" + quantity + "缓冲区", "学校周边" + quantity + "，" + PAIR]:
        plan = parse("CGCS2000，" + words, None, True)
        assert plan.action == "buffer" and plan.query["radius"] == expected
        assert plan.query["source"] == 4490 and plan.query["epsg"] == 4547


def test_K07_03_one_declared_role_still_needs_the_other(tmp_path):
    app = Service(Project(tmp_path / "地块.smartapp"))
    k = app.db.create()
    first = run(app, k, "CGCS2000，源 EPSG:4490，" + GOAL, layers())
    assert first["pending"] and first["current"] is None
    assert run(app, k, "计算投影 EPSG:32650")["pending"]
    done = run(app, k, "计算投影 EPSG:4547")
    assert proof(done)["epsg"]["turn"] == 3


def test_K07_03_rejected_datum_keeps_inputs_and_only_quotes_correction(tmp_path):
    app = Service(Project(tmp_path / "修改声明.smartapp"))
    k = app.db.create()
    first = run(app, k, "WGS84，" + PAIR + "，" + GOAL, layers())
    assert not first["current"] and first["pending"]
    assert "大地基准" in first["entries"][-1]["answer"]
    revised = run(app, k, "CGCS2000，" + PAIR + "，" + GOAL)
    assert revised["current"]["version"] == 1 and proof(revised)["epsg"]["turn"] == 2
