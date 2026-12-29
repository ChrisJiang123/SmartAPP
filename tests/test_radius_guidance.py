"""Archived declaration cases. Ask for a definite radius without guessing a value."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec import zh
from sa_spec.models import Issue
from sa_tools.project import Project
from test_declared_buffer import school
from test_lineage import run

DIMENSIONS = [
    "直径200米",
    "直径为一公里",
    "用两百米作为直径",
    "直徑２００米",
    "半径100米，直径200米",
    "直径100米或200米",
    "直径2",
    "圆的周长500米",
    "以周长为一公里",
    "缓冲带总宽200米",
    "缓冲区的宽度为500米",
    "缓冲宽度为300米",
    "全宽200米",
    "diameter 200m",
    "Φ200米",
    "⌀200m",
    "宽度为一百米",
    "宽500米",
]

UNKNOWN = [
    "半径未知",
    "半径待确认",
    "半径暂未核实",
    "缓冲距离待定",
    "距离还没确定",
    "半径我不清楚",
    "我不知道半径",
    "未确定缓冲区的半径",
    "半径可能是两百米",
    "半径为五百左右",
    "半径未知，暂用500米",
    "半径两百米待核实",
    "半径还未填写",
    "半径另定",
    "半径先随便选",
    "半径未知，半径你定",
    "半径为200，单位未知",
    "单位待定，半径2",
    "半径不能用300米",
    "半径并非两百米",
    "别用三百米",
    "半径尚未确定",
    "半径请核实",
    "半径未填",
    "半径大约五百",
    "缓冲距离约为两百米",
    "半径应该是五百米",
    "可能用500米",
    "半径500米上下",
]

CONFLICTS = [
    "半径300米，改为500",
    "300米或改用500",
    "300米，另一种选500",
    "三百米，改为五百",
    "二百，或四百米",
    "半径三百米，或五百",
    "半径三百米，还是四百",
    "两百米到",
    "200米至",
    "半径为500米～",
    "200米或",
    "半径为200米，半径待定",
    "半径两百米，距离改为五百",
    "半径为1公里，另用2",
    "半径两百米，备选三百",
    "半径二百米或三百米，另用四百",
    "半径300米、另一个500",
    "半径是五百到",
    "半径2，单位公里",
    "半径2，单位为公里",
    "半径2，按公里算",
    "半径单位公里，半径2",
    "半径200米，单位公里",
    "半径2，单位是km",
]

OUTSIDE = ["半径0米", "0.009米", "50.001公里", "五十公里半", "半径六万米", "50001米"]


def sentence(phrase):
    return f"学校周边做缓冲区，{phrase}，按地块统计覆盖面积。"


@pytest.mark.parametrize(
    "phrase,reason",
    [
        (item, reason)
        for cases, reason in [
            (DIMENSIONS, "radius_dimension"),
            (UNKNOWN, "radius_unclear"),
            (CONFLICTS, "radius_conflict"),
            (OUTSIDE, "radius_range"),
        ]
        for item in cases
    ],
)
def test_K18_03_K07_03_no_partial_radius_or_default(phrase, reason):
    with pytest.raises(Issue) as caught:
        parse(sentence(phrase), None, True)
    assert str(caught.value) == reason
    assert "半径" in zh.ERRORS[reason]


@pytest.mark.parametrize(
    "phrase,reason",
    [
        ("直径200米", "radius_dimension"),
        ("半径未知，暂用500米", "radius_unclear"),
        ("半径300米，改为500", "radius_conflict"),
    ],
)
def test_K18_03_K07_03_correct_without_reattaching_after_reopen(tmp_path, phrase, reason):
    path = tmp_path / "半径核对.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    first = run(app, key, sentence(phrase), school())
    msg = first["entries"][-1]
    assert first["pending"] and first["current"] is None
    assert msg["answer"] == zh.ERRORS[reason] and not msg.get("options")
    app = Service(Project(path))
    fixed = run(app, key, sentence("半径120米"))
    current = fixed["current"]
    assert current["query"]["radius"] == 120 and current["version"] == 1
    assert current["origins"]["radius"]["turn"] == 2
    assert "120米" in current["origins"]["radius"]["quote"]
    assert run(app, key, "改为直径500米")["current"] == current
    assert run(app, key, "半径改为300米")["current"]["query"]["radius"] == 300
