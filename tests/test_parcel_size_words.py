"""Short size questions are local to the named parcel, not radius or map-unit edits."""

import pytest
from test_gis import files
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, mapped


@pytest.mark.parametrize(
    "words,field,answer",
    [
        ("地块0有多大", "area", "整块面积为 10000"),
        ("地块0多大", "area", "整块面积为 10000"),
        ("请查一下地块0的面积多大", "area", "整块面积为 10000"),
        ("第1版的宗地编号 0 的整块面积有多大？", "area", "整块面积为 10000"),
        ("地块0已覆盖面积多大", "covered", "覆盖面积为 10000"),
        ("地块2的未覆盖面积有多大", "remaining", "未覆盖面积为 10000"),
        ("地块2的覆盖面积多大", "covered", "覆盖面积为 0"),
        ("地块0的面积按亩算", "area", "整块面积约为 15 亩"),
        ("地块0的面积按公顷显示", "area", "整块面积约为 1 公顷"),
        ("地块0的覆盖面积用 km² 表示", "covered", "覆盖面积约为 0.01 平方公里"),
        ("地块2未覆盖面积按 HA 计算", "remaining", "未覆盖面积约为 1 公顷"),
    ],
)
def test_K07_03_K07_06_K18_03_ask_size_without_revising_the_map(tmp_path, words, field, answer):
    app, key, first = mapped(tmp_path / "简短问法.smartapp", BUFFER)
    reply = run(app, key, words)
    item = reply["entries"][-1]
    assert answer in item["answer"] and item["parcelLookup"]["measurement"] == field
    assert reply["current"] == first and not reply["pending"]
    assert "平方米" in item["answer"]
    assert "displayUnit" not in first


def test_K07_03_K18_03_size_must_not_hide_an_edit_or_filter(tmp_path):
    app, key, first = mapped(tmp_path / "区分修改.smartapp", BUFFER)
    for words in [
        "地块0面积大于100亩吗",
        "地块0面积按亩显示并改成400米",
        "地块0多大，改成400米",
        "地块0面积按亩和公顷算",
        "地块0和地块1的面积多大",
        "地块0的面积按英亩算",
        "地块0的变化面积多大",
        "地块0有多大用地红线",
        "地块800米有多大",
        "地块800m多大",
    ]:
        same = run(app, key, words)
        assert same["current"] == first and not same["pending"]
        assert "parcelLookup" not in same["entries"][-1]
    assert "地块编号" in run(app, key, "地块800米多大")["entries"][-1]["answer"]
    with_files = run(app, key, "地块0多大", files())
    assert with_files["current"] == first and "附件" in with_files["entries"][-1]["answer"]
    second = run(app, key, "按公顷显示")["current"]
    assert second["version"] == 2 and second["displayUnit"] == "公顷"
    assert run(app, key, "地块0面积按亩算")["current"] == second
    assert run(app, key, "撤销")["current"] == first


def test_K07_06_K18_03_literal_and_missing_rows(tmp_path):
    app, key, first = mapped(tmp_path / "编号.smartapp", NEAR, ("800米", "1", "2"))
    stated = run(app, key, "地块“800米”有多大")
    assert stated["current"] == first and "整块面积为 10000" in stated["entries"][-1]["answer"]
    missed = run(app, key, "地块1有多大")
    assert (
        "未入选" in missed["entries"][-1]["answer"] and "平方米" not in missed["entries"][-1]["answer"]
    )
