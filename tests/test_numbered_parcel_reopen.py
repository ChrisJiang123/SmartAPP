"""A leading parcel ID remains literal in the copied history and in redo."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_parcel_lookup import NEAR, mapped


def test_K01_04_K07_06_K11_03_reopen_the_numbered_parcel_and_query_two_editions(tmp_path):
    source = tmp_path / "地块001.smartapp"
    app, key, first = mapped(source, NEAR, ("001", "1", "西  2"))
    small = run(app, key, "001号地块有多大")
    assert "地块“001”整块面积为 10000" in small["entries"][-1]["answer"]
    second = run(app, key, "改成800米")["current"]
    selected = run(app, key, "1号地块离水源多远")["entries"][-1]
    assert selected["parcelLookup"]["row"]["distance"] == 700
    other = Service(Project(shutil.copytree(source, tmp_path / "新位置.smartapp")))
    assert other.db.read(key)["entries"][-1] == selected
    for words, identifier, answer in [
        ("第1版的001号地块面积按亩算", "001", "15 亩"),
        ("1号地块离水源多远", "1", "700 米"),
        ("001号地块离水源多远", "001", "500 米"),
        ("第1版的1号地块在哪", "1", "未入选"),
        ("“西  2”号地块入选了吗", "西  2", "未入选"),
    ]:
        state = run(other, key, words)
        item = state["entries"][-1]
        assert item["parcelLookup"]["id"] == identifier and answer in item["answer"]
        assert state["current"] == second
    assert run(other, key, "撤销")["current"] == first
    assert "未入选" in run(other, key, "定位1号地块")["entries"][-1]["answer"]
    assert run(other, key, "重做")["current"] == second
    assert run(other, key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 2
    assert len(app.db.read(key)["entries"]) == 4
