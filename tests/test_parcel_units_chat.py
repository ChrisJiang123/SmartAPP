"""A unit word may belong to a literal ID, a follow-up question or a map edit."""

import pytest
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, mapped


@pytest.mark.parametrize(
    "words,field,canonical,value,summary",
    [
        ("地块0的面积是多少亩", "area", "亩", 15, "整块面积约为 15 亩"),
        ("地块0多少亩", "area", "亩", 15, "整块面积约为 15 亩"),
        ("请查地块0有多少公顷", "area", "公顷", 1, "整块面积约为 1 公顷"),
        ("地块0的面积换算成亩", "area", "亩", 15, "整块面积约为 15 亩"),
        ("宗地编号0的整块面积是多少平方千米？", "area", "平方公里", 0.01, "整块面积约为 0.01 平方公里"),
        ("地块0的已覆盖面积是多少 km²", "covered", "平方公里", 0.01, "覆盖面积约为 0.01 平方公里"),
        ("地块2的未覆盖面积是多少 HA", "remaining", "公顷", 1, "未覆盖面积约为 1 公顷"),
        ("地块2的覆盖面积是多少亩", "covered", "亩", 0, "覆盖面积为 0 亩"),
        ("地块2被覆盖了多少公顷", "covered", "公顷", 0, "覆盖面积为 0 公顷"),
        (
            "第1版的地块0的覆盖面积换算为ＫＭ^２",
            "covered",
            "平方公里",
            0.01,
            "覆盖面积约为 0.01 平方公里",
        ),
        ("地块0的面积是多少 m²", "area", "平方米", 10000, "整块面积为 10000"),
    ],
)
def test_K07_06_K07_16_named_display_field(tmp_path, words, field, canonical, value, summary):
    app, key, first = mapped(tmp_path / "回答单位.smartapp", BUFFER)
    state = run(app, key, words)
    assert state["current"] == first and not state["pending"]
    entry = state["entries"][-1]
    assert summary in entry["answer"]
    report = entry["parcelLookup"]
    assert report["measurement"] == field and report["displayUnit"] == canonical
    assert report["displayArea"] == value
    assert bool(entry["notices"]) == (canonical != "平方米")
    assert "平方米" in entry["answer"]


@pytest.mark.parametrize("literal", ["800米", "０８００Ｍ", "A  1亩", "西区  １ ha", "m2"])
def test_K07_03_K18_03_only_the_suffix_unit_is_normalized(tmp_path, literal):
    app, key, first = mapped(tmp_path / "原编号.smartapp", NEAR, (literal, "1", "2"))
    result = run(app, key, f"地块“{literal}”的面积是多少公顷")
    assert result["current"] == first
    answer = result["entries"][-1]
    assert answer["parcelLookup"]["id"] == literal and "整块面积约为 1 公顷" in answer["answer"]


def test_K07_03_K18_03_reject_compound_or_ambiguous_requests(tmp_path):
    app, key, first = mapped(tmp_path / "保留范围.smartapp", BUFFER)
    for invalid in [
        "地块0的面积是多少亩和公顷",
        "地块0有多少英亩",
        "地块0的距离是多少亩",
        "地块800米有多少亩",
        "地块800m覆盖了多少公顷",
        "地块0的面积换算为亩并改成400米",
        "地块0的面积超过多少亩",
        "地块0的面积是多少亩，删除其他地块",
    ]:
        state = run(app, key, invalid)
        assert state["current"] == first
        assert "parcelLookup" not in state["entries"][-1] and not state["pending"]
    assert "地块编号" in run(app, key, "地块800米有多少亩")["entries"][-1]["answer"]
    converted = run(app, key, "把面积单位改为公顷")["current"]
    assert converted["version"] == 2 and converted["displayUnit"] == "公顷"
    assert run(app, key, "地块0有多少亩")["current"] == converted
    assert run(app, key, "撤销")["current"] == first
