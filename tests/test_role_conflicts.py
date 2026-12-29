"""Recover the coordinate role in the original request without guessing a second EPSG code."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_buffer_guide import layers
from test_lineage import run
from test_survey import sample
from test_zonal import example

SURVEY = "检查测绘控制点和检查点的误差"
ZONAL = "比较两期影像，第2波段，阈值15，按地块统计变化面积"
CONTEXTS = [
    ("源 EPSG:4490，计算投影 ", "，学校周边300米缓冲区", "epsg", layers),
    ("源 ", "，计算投影 EPSG:4547，学校周边300米缓冲区", "source", layers),
    (SURVEY + "，共同投影 ", "，1985 国家高程基准", "epsg", lambda: [sample()]),
    (ZONAL + "，地块源 ", "。", "source", example),
]
AMBIGUOUS = [
    "EPSG:4547，或 4548",
    "EPSG:4547，还是 4548",
    "ＥＰＳＧ：４５４７；也可能是 ４５４８",
    "EPSG:4547，另一候选为 4548",
    "EPSG:4547（或者是 4548）",
    "4548 或 EPSG:4547",
]


@pytest.mark.parametrize("start,end,field,make", CONTEXTS)
@pytest.mark.parametrize("codes", AMBIGUOUS)
def test_K07_03_K18_03_competing_codes_explain_the_role(tmp_path, start, end, field, make, codes):
    good = start + "EPSG:4547" + end
    known = parse(good, None, True)
    assert known.query[field] == 4547
    bad = start + codes + end
    for previous in [None, known.query]:
        with pytest.raises(Issue):
            parse(bad, previous, True)
    app = Service(Project(tmp_path / "投影疑问.smartapp"))
    state = run(app, app.db.create(), bad, make())
    assert not state["current"]
    entry = state["entries"][-1]
    assert not entry.get("options") and not entry.get("basisQuestions")
    assert any(token in entry["answer"] for token in ("坐标系", "共同投影", "地块源 EPSG"))


@pytest.mark.parametrize("codes", ["EPSG:4547 与 4548", "EPSG:4547；4548", "4548 还是 EPSG:4547"])
def test_K07_03_ambiguous_shared_code_is_not_a_direction(tmp_path, codes):
    app = Service(Project(tmp_path / "方向.smartapp"))
    state = run(app, app.db.create(), codes + "，学校周边300米缓冲区", layers())
    entry = state["entries"][-1]
    assert not state["current"] and not entry.get("options") and "坐标系" in entry["answer"]


def test_K07_03_keep_four_digit_distances_year_and_threshold():
    for radius, value in [("4548 米", 4548), ("4548m", 4548), ("4548.5 米", 4548.5)]:
        text = "源 EPSG:4490，计算投影 EPSG:4547，" + radius + "缓冲区，按地块统计覆盖面积。"
        query = parse(text, None, True).query
        assert (query["source"], query["epsg"], query["radius"]) == (4490, 4547, value)
    assert parse(SURVEY + "，EPSG:4547 与 1985 国家高程基准。", None, True).query == {
        "epsg": 4547,
        "datum": "1985 国家高程基准",
    }
    pair = parse("比较两期影像，第2波段，阈值4548，地块源 EPSG:4547，按地块统计变化面积。", None, True)
    assert pair.query == {"band": 2, "threshold": 4548, "source": 4547}
