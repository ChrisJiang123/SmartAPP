"""Removing a file, export or projection clause must not create a distance or a choice."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_declared_buffer import school
from test_lineage import run


@pytest.mark.parametrize(
    "sep", ["CSV点表", "ＣＳＶ点位", "CSV点坐标", "导出已覆盖面", "导出地块未覆盖区域", "输出覆盖面图层"]
)
@pytest.mark.parametrize(
    "before,after",
    [
        ("3", "00米"),
        ("3.", "15米"),
        ("三", "百米"),
        ("2", "公里"),
        ("０．", "２ＫＭ"),
        ("三百米或三", "百米"),
        ("20", "0米或300米"),
        ("半", "米"),
    ],
)
def test_K18_03_K07_03_radius_cannot_cross_a_separate_instruction(sep, before, after):
    with pytest.raises(Issue):
        parse("学校周边" + before + sep + after + "做缓冲", None, True)


@pytest.mark.parametrize(
    "sep", ["EPSG:4547", "同用EPSG:4547", "源坐标系为EPSG:4547", "计算投影EPSG:4547"]
)
@pytest.mark.parametrize(
    "before,after", [("三", "百米"), ("三百米或三", "百米"), ("半", "个公里"), ("一", "点五公里")]
)
def test_K18_03_K07_03_epsg_cannot_disappear_from_the_middle_of_chinese_radius(sep, before, after):
    with pytest.raises(Issue):
        parse("学校周边" + before + sep + after + "做缓冲", None, True)


@pytest.mark.parametrize(
    "words,radius",
    [
        ("学校周边三百米做缓冲导出已覆盖面", 300),
        ("CSV点表周边半公里缓冲，导出未覆盖区域", 500),
        ("学校周边三百米EPSG:4547做缓冲", 300),
        ("EPSG:4547学校周边三百米缓冲", 300),
        ("给CSV点位做０．２ＫＭ缓冲并输出地块未覆盖面图层", 200),
    ],
)
def test_K18_03_keep_complete_adjacent_distance(words, radius):
    plan = parse(words, None, True)
    assert plan.action == "buffer" and plan.query["radius"] == radius


def test_K01_05_K18_03_failed_combination_keeps_prior_map_and_no_export(tmp_path):
    app = Service(Project(tmp_path / "半径.smartapp"))
    k = app.db.create()
    prior = run(app, k, "学校周边50米缓冲", school())["current"]
    assert prior
    for words in [
        "学校周边3导出覆盖面00米做缓冲",
        "学校周边三EPSG:4547百米做缓冲",
        "学校周边20CSV点表0米或300米做缓冲",
    ]:
        state = run(app, k, words, school())
        last = state["entries"][-1]
        assert state["current"] == prior
        assert not last.get("options") and not last.get("version") and not last.get("bufferBundle")
    result = run(app, k, "学校周边三百米做缓冲，导出覆盖面", school())["current"]
    assert result["query"]["radius"] == 300 and result["query"]["export_coverage"]
    assert run(app, k, "撤销")["current"] == prior
