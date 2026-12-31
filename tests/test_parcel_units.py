"""Distance-like identifiers in questions must not change the map or invalidate redo."""

import pytest
from test_lineage import run
from test_parcel_lookup import mapped


@pytest.mark.parametrize(
    "question",
    [
        "地块800米的面积是多少",
        "地块 800 米的面积",
        "地块800米的距离是多少",
        "地块800米离水源多远",
        "地块800米面积有多少",
        "地块八百米的面积是多少",
        "地块半公里面积",
        "请查地块800m的覆盖面积是多少",
        "请统计地块 0.8 km 的面积",
        "地块 800 米的地块面积是多少",
        "地块８００Ｍ的面积是多少",
        "地块800米的变化面积是多少",
        "地块编号800米的未覆盖面积是多少",
        "第1版宗地800米的面积是多少",
    ],
)
def test_K03_02_K07_06_K07_16_ask_which_meaning_before_changing_radius(tmp_path, question):
    app, key, first = mapped(tmp_path / "数字地块.smartapp", labels=("800米", "1", "2"))
    second = run(app, key, "改成700米")["current"]
    assert run(app, key, "撤销")["current"] == first
    state = run(app, key, question)
    assert state["current"] == first and not state["pending"]
    entry = state["entries"][-1]
    assert "地块编号" in entry["answer"] and "距离" in entry["answer"]
    assert "parcelLookup" not in entry
    exact = run(app, key, "定位地块“800米”")
    assert exact["entries"][-1]["parcelLookup"]["row"]["area"] == 10000
    assert exact["current"] == first
    assert run(app, key, "重做")["current"] == second


@pytest.mark.parametrize(
    "word",
    [
        "统计地块800米内的面积",
        "地块800米以内的面积是多少",
        "离水源800米以内的地块面积是多少",
        "地块，半径改成800米",
        "改成 0.8 公里",
    ],
)
def test_K07_06_K07_16_explicit_range_still_modifies_distance(tmp_path, word):
    app, key, first = mapped(tmp_path / "周边.smartapp", labels=("800米", "1", "2"))
    current = run(app, key, word)["current"]
    assert first["count"] == 1
    assert current["version"] == 2 and current["query"]["radius"] == 800 and current["count"] == 2
