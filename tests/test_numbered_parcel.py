"""A number followed by 号 is a literal feature ID, not a selection by rank."""

import pytest
from test_gis import files
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, mapped
from test_zonal_lookup import zone_map


@pytest.mark.parametrize(
    "phrase,field,words",
    [
        ("001号地块有多大", "area", "整块面积为 10000"),
        ("请查一下 001 号地块的面积", "area", "整块面积为 10000"),
        ("第1版的001号地块面积按亩算", "area", "整块面积约为 15 亩"),
        ("001号宗地的距离是多少", "distance", "最近距离为 500"),
        ("001号地块离水源多远", "distance", "到水源的最近距离为 500"),
        ("第 1 版的第 001 号地块离水源多远", "distance", "最近距离为 500"),
        ("第001号地块在哪", None, "已入选"),
        ("在图上标出第1版的001号地块", None, "已入选"),
        ("定位001号地块", None, "已入选"),
        ("001号地块入选了吗", None, "已入选"),
    ],
)
def test_K07_06_K07_16_version_and_number_are_separate(tmp_path, phrase, field, words):
    app, key, first = mapped(tmp_path / "不同编号.smartapp", NEAR, ("001", "1", "西  2"))
    second = run(app, key, "改成800米")["current"]
    before = run(app, key, phrase)
    assert before["current"] == second and not before["pending"]
    entry = before["entries"][-1]
    assert words in entry["answer"]
    item = entry["parcelLookup"]
    assert item["id"] == "001" and item.get("measurement") == field
    assert item["version"] == (1 if "版" in phrase else 2)
    assert run(app, key, "1号地块离水源多远")["entries"][-1]["parcelLookup"]["row"]["distance"] == 700
    assert "未入选" in run(app, key, "第1版的1号地块入选了吗")["entries"][-1]["answer"]
    assert run(app, key, "撤销")["current"] == first


@pytest.mark.parametrize(
    "name,token",
    [
        ("００１", "００１"),
        ("西  2", "“西  2”"),
        ("800米", '"800米"'),
        ("A.3/2", "A.3/2"),
        ("001号地块", "“001号地块”"),
    ],
)
def test_K07_06_K07_16_keep_width_quotes_and_spaces(tmp_path, name, token):
    app, key, first = mapped(tmp_path / "原文.smartapp", BUFFER, (name, "1", "2"))
    for phrase in [
        f"{token}号地块的覆盖率是多少",
        f"查看{token}号地块的覆盖面积",
        f"第1版的{token}号宗地在哪",
    ]:
        state = run(app, key, phrase)
        assert state["current"] == first and state["entries"][-1]["parcelLookup"]["id"] == name


def test_K07_03_K07_16_do_not_infer_order_or_merge_identifiers(tmp_path):
    app, key, first = mapped(tmp_path / "歧义.smartapp", BUFFER, ("01", "800m", "2"))
    for phrase in [
        "0号地块1的面积",
        "第1块地的面积",
        "第一块地有多大",
        "01号地块和2号地块在哪",
        "01号地块的面积，改成400米",
        "01号地块的面积大于100亩吗",
        "800m号地块的面积",
        "800米号地块有多大",
        "定位800m号地块",
        "1版01号地块有多大",
        "0 1号地块在哪",
    ]:
        state = run(app, key, phrase)
        assert state["current"] == first and not state["pending"]
        assert "parcelLookup" not in state["entries"][-1]
    assert "地块编号" in run(app, key, "800米号地块有多大")["entries"][-1]["answer"]
    assert "附件" in run(app, key, "01号地块有多大", files())["entries"][-1]["answer"]
    app, key, original = zone_map(tmp_path / "分区.smartapp")
    one = run(app, key, "5号地块的变化面积是多少")
    assert one["current"] == original and one["entries"][-1]["parcelLookup"]["id"] == "5"
