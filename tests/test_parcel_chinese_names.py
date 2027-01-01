"""A delimited Chinese parcel ID is literal. A scope or list is not an ID."""

import pytest
from sa_agent.point_request import parcel_request
from test_lineage import run
from test_parcel_lookup import BUFFER, mapped


@pytest.mark.parametrize(
    "words,code,reading",
    [
        ("地块东区的面积是多少", "东区", "整块面积为 10000"),
        ("查一下宗地西区的未覆盖面积", "西区", "未覆盖面积为 0"),
        ("第 1 版的地块东区的距离是多少米", "东区", "最近距离为 500 米"),
        ("地块西区的覆盖比例是多少", "西区", "覆盖率为 100%"),
        ("编号为东区的地块的面积按公顷算", "东区", "整块面积约为 1 公顷"),
        ("定位编号是西区的地块", "西区", "覆盖面积为"),
        ("宗地编号为东区的编号来源", "东区", "第 1 个要素"),
        ("编号为西区的宗地离水源多远", "西区", "最近距离为 700 米"),
        ("在图上标出编号是“东区和西区”的地块", "东区和西区", "未覆盖面积为 10000"),
    ],
)
def test_K07_03_K07_06_K07_16_delimited_chinese_id(tmp_path, words, code, reading):
    app, key, first = mapped(
        tmp_path / "核对东西区.smartapp", "水源周围900米缓冲", ("东区", "西区", "东区和西区")
    )
    state = run(app, key, words)
    assert state["current"] == first and not state["pending"]
    entry = state["entries"][-1]
    assert entry["parcelLookup"]["id"] == code
    assert f"地块“{code}”" in entry["answer"] and reading in entry["answer"]


@pytest.mark.parametrize(
    "words",
    [
        "地块内的变化面积是多少",
        "地块外的面积是多少",
        "地块全部的面积",
        "地块选中的面积是多少",
        "宗地范围内的面积是多少",
        "地块东区和西区的面积",
        "地块东区与西区的位置",
        "地块东区以及西区的面积",
        "编号为东区或西区的宗地面积是多少",
        "地块距水源八百米的面积是多少",
        "编号为一公里的地块在哪",
        "地块八百米的面积",
        "编号是第一块的宗地入选了吗",
        "地块东区的面积改成一亩",
        "地块删除的面积",
        "地块东区面积是多少",
        "地块东 区的面积",
        "地块编号是东区和西区的面积是多少",
    ],
)
def test_K07_06_K18_03_do_not_guess_a_parcel_from_scope_or_an_edit(words):
    assert parcel_request(words) is None


def test_K07_06_K18_03_quote_ambiguous_names_and_preserve_the_map(tmp_path):
    app, key, first = mapped(tmp_path / "保留空格.smartapp", BUFFER, ("东  区", "一公里", "全部"))
    for code in ("东  区", "一公里", "全部"):
        state = run(app, key, f"编号为“{code}”的地块面积是多少")
        assert state["current"] == first
        assert state["entries"][-1]["parcelLookup"]["id"] == code
    for words in ["地块东区和西区的面积", "地块八百米的面积", "地块东区的面积，改成500米"]:
        state = run(app, key, words)
        assert state["current"] == first and not state["pending"]
        assert "parcelLookup" not in state["entries"][-1]
