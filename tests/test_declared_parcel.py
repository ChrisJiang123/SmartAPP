"""An explicit ID is data, never an instruction to change the current radius."""

import pytest
from test_gis import files
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, mapped


@pytest.mark.parametrize(
    "phrase,identifier,measure,expected",
    [
        ("编号为001的地块面积是多少", "001", "area", "整块面积为 10000"),
        ("请查一下 地块编号为 001 的面积是多少", "001", "area", "整块面积为 10000"),
        ("编号是001的宗地离水源多远", "001", "distance", "最近距离为 500 米"),
        ("定位编号为001的地块", "001", None, "已入选"),
        ("地块编号是1入选了吗", "1", None, "未入选"),
        ("第1版的编号为1的地块在哪", "1", None, "未入选"),
        ("标出第1版的编号是“西  2”的宗地", "西  2", None, "未入选"),
        (
            '编号为"西  2"的地块的编号来源',
            "西  2",
            None,
            "第 2 个文件“地块.geojson”的第 3 个要素，编号取自字段 id。",
        ),
    ],
)
def test_K07_03_K07_06_K07_16_declared_id_uses_the_saved_parcel(
    tmp_path, phrase, identifier, measure, expected
):
    app, key, first = mapped(tmp_path / "明确编号.smartapp", NEAR, ("001", "1", "西  2"))
    state = run(app, key, phrase)
    assert state["current"] == first and not state["pending"]
    item = state["entries"][-1]
    assert expected in item["answer"]
    assert item["parcelLookup"]["id"] == identifier
    assert item["parcelLookup"].get("measurement") == measure
    assert item["parcelLookup"]["version"] == 1


def test_K07_06_K07_16_K18_03_explicit_id_does_not_merge_tokens_or_change_radius(tmp_path):
    app, key, first = mapped(tmp_path / "按原文.smartapp", BUFFER, ("００１", "800m", "A.2/3"))
    for text, name in [
        ("宗地编号是００１的未覆盖面积是多少", "００１"),
        ("第 1 版的编号为 A.2/3 的地块的覆盖率是多少", "A.2/3"),
        ("编号是“800m”的地块已覆盖面积是多少", "800m"),
    ]:
        state = run(app, key, text)
        assert state["current"] == first and state["entries"][-1]["parcelLookup"]["id"] == name
    for phrase in [
        "编号是800m的地块的覆盖面积是多少",
        "定位编号为800米的宗地",
        "宗地编号是八百米的面积",
        "地块编号为８００Ｍ的距离是多少",
    ]:
        state = run(app, key, phrase)
        last = state["entries"][-1]
        assert "地块编号" in last["answer"] and "引号" in last["answer"]
        assert "parcelLookup" not in last and state["current"] == first and not state["pending"]
    for bad in [
        "编号为００ １的地块在哪",
        "编号为００１和800m的宗地有多大",
        "编号为A.2/3的地块面积大于1亩吗",
        "编号为００１的地块，改成400米",
        "地块编号是００１的面积，改成600米",
        "编号为001的第一块地在哪",
    ]:
        state = run(app, key, bad)
        assert state["current"] == first and not state["pending"]
        assert "parcelLookup" not in state["entries"][-1]
    state = run(app, key, "编号为００１的地块有多大", files())
    assert state["current"] == first and "附件" in state["entries"][-1]["answer"]
