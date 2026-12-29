"""One malformed survey declaration may be re-entered, never inferred from a file."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_lineage import run
from test_survey import sample
from test_survey_code_boundaries import DATUM, GOAL

BROKEN = [
    "EPSG:",
    "EPSG:454",
    "EPSG:04547",
    "EPSG:4547000",
    "EPSG:4547.8",
    "EPSG:4547. 5",
    "平面投影 EPSG:4547.0",
    "ＥＰＳＧ：４５ ４７",
    "投影：4526",
    "坐标系是4526",
    "计算投影：",
]


@pytest.mark.parametrize("fragment", BROKEN)
def test_K18_03_K07_03_preserve_only_a_confirmed_datum(tmp_path, fragment):
    path = tmp_path / "重填.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    text = GOAL + fragment + "；" + DATUM + "。"
    with pytest.raises(Issue):
        parse(text, None, True)
    doc = sample().model_copy(update={"source_epsg": 4546})
    result = run(app, key, text, [doc])
    row = result["entries"][-1]
    assert result["pending"] and not result["current"]
    assert row["user"] == text and not row["options"] and row["choiceKind"] == "source_epsg"
    assert "EPSG" in row["answer"] and "核实" in row["answer"]
    assert row["basisQuestions"] == [
        {"missing": ["epsg"], "parts": [GOAL[:-1], "，", {"fields": ["epsg"]}, "；", DATUM, "。", ""]}
    ]
    assert set(row["pendingOrigins"]) == {"datum"}
    assert doc.source_epsg == 4546
    app = Service(Project(path))
    assert not run(app, key, "EPSG:4547.0")["current"]
    state = run(app, key, "EPSG:4547")
    out = state["current"]
    assert out and out["version"] == 1 and not state["pending"]
    assert out["origins"]["datum"] == {"source": "user", "turn": 1, "quote": DATUM, "value": DATUM}
    assert out["origins"]["epsg"] == {"source": "user", "turn": 3, "quote": "EPSG:4547", "value": 4547}
    assert run(app, key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 1


@pytest.mark.parametrize(
    "fragment",
    [
        "EPSG:4547 4548",
        "EPSG:4,547",
        "EPSG:4547，EPSG:",
        "EPSG:4547 转为 4526",
        "EPSG:4547米",
        "EPSG:4547e1",
        "EPSG:4547/4526",
        "EPSG:4490",
        "EPSG:999999",
        "EPSG:，地块面积",
        "EPSG:4547，坐标系是4526",
        "EPSG:4547，或 4548",
        "EPSG:4526，投影待核实",
        "检查 EPSG:4547.25 的坐标",
    ],
)
def test_K18_03_K02_02_never_offer_partial_replacement(tmp_path, fragment):
    app = Service(Project(tmp_path / "多重声明.smartapp"))
    key = app.db.create()
    result = run(app, key, GOAL + fragment + "；" + DATUM + "。", [sample()])
    assert not result["current"]
    assert not result["entries"][-1].get("basisQuestions")
    assert not run(app, key, "EPSG:4547")["current"]
