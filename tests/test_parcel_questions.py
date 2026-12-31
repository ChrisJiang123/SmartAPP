"""Single-value follow-ups must not be treated as distance edits."""

import pytest
from test_gis import files
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, mapped
from test_zonal_lookup import zone_map


@pytest.mark.parametrize(
    "start,words,field,summary",
    [
        (NEAR, "地块0离水源多远", "distance", "到水源的最近距离为 500"),
        (NEAR, "帮我查一下地块 0 距离水源有多远？", "distance", "到水源的最近距离为 500"),
        (NEAR, "第 1 版的宗地编号0的距离是多少", "distance", "最近距离为 500"),
        (NEAR, "地块0的面积是多少", "area", "整块面积为 10000"),
        (NEAR, "查看地块0的面积", "area", "整块面积为 10000"),
        (NEAR, "地块0有多少平方米", "area", "整块面积为 10000"),
        (BUFFER, "请查地块0的已覆盖面积", "covered", "覆盖面积为 10000"),
        (BUFFER, "地块2覆盖了多少", "covered", "覆盖面积为 0"),
        (BUFFER, "地块2的覆盖面积是多少", "covered", "覆盖面积为 0"),
        (BUFFER, "地块2的未覆盖面积是多少", "remaining", "未覆盖面积为 10000"),
        (BUFFER, "宗地 2 的整块面积有多少", "area", "整块面积为 10000"),
        (BUFFER, "地块1的地块面积是多少", "area", "整块面积为 10000"),
        (BUFFER, "宗地2的距离是多少米", "distance", "最近距离为 900"),
    ],
)
def test_K07_06_K07_16_answer_one_field_with_unit(tmp_path, start, words, field, summary):
    app, key, first = mapped(tmp_path / "地块.smartapp", start)
    state = run(app, key, words)
    assert state["current"] == first and not state["pending"]
    entry = state["entries"][-1]
    lookup = entry["parcelLookup"]
    assert lookup["measurement"] == field and lookup["version"] == 1
    assert summary in entry["answer"] and f"地块“{lookup['id']}”" in entry["answer"]
    assert "米" in entry["answer"] and ("平方米" in entry["answer"]) == (field != "distance")
    if field == "area":
        assert "覆盖面积" not in entry["answer"]
    if field == "covered":
        assert "未覆盖面积" not in entry["answer"]


@pytest.mark.parametrize("label", ["800米", "０８００Ｍ", "A  1", "地块800米的面积", "00", "A/02"])
def test_K07_16_quote_literal_name_and_keep_redo(tmp_path, label):
    app, key, first = mapped(tmp_path / "编号.smartapp", labels=(label, "1", "2"))
    second = run(app, key, "改成700米")["current"]
    assert run(app, key, "撤销")["current"] == first
    for word in (f"地块“{label}”的面积是多少", f'第1版的宗地 "{label}" 的距离'):
        state = run(app, key, word)
        assert state["current"] == first
        assert state["entries"][-1]["parcelLookup"]["id"] == label
    assert run(app, key, "重做")["current"] == second


def test_K07_06_missing_record_or_different_analysis(tmp_path):
    app, key, first = mapped(tmp_path / "该版.smartapp")
    for word, reason in [
        ("地块1的面积是多少", "未入选"),
        ("地块0的覆盖面积", "缓冲区"),
        ("地块0离学校多远", "地物"),
        ("地块800m距离水源有多远", "地块编号"),
        ("地块800米覆盖了多少", "地块编号"),
        ("地块800米有多少平方米", "地块编号"),
        ("地块 800 米离学校多远", "地块编号"),
        ("宗地01的距离", "编号"),
    ]:
        state = run(app, key, word)
        assert state["current"] == first
        answer = state["entries"][-1]["answer"]
        assert reason in answer and "平方米" not in answer and "500" not in answer
    supplied = run(app, key, "地块0的面积是多少", files())
    assert "附件" in supplied["entries"][-1]["answer"] and supplied["current"] == first
    app, key, first = zone_map(tmp_path / "影像.smartapp")
    for word in ("地块5的面积是多少", "地块5的覆盖面积是多少", "地块5离水源多远"):
        state = run(app, key, word)
        assert state["current"] == first and "影像变化" in state["entries"][-1]["answer"]
        assert "平方米" not in state["entries"][-1]["answer"]
