"""The question suggested after an ambiguous NoData request must itself work."""

import pytest
from sa_agent.point_request import parcel_request
from test_lineage import run
from test_zonal_lookup import zone_map


@pytest.mark.parametrize(
    "words,field",
    [
        ("地块6的无效像元总数是多少", "invalid_count"),
        ("地块6的缺测像元总数", "invalid_count"),
        ("地块6的仅前期无效像元总数", "before_only_invalid_count"),
        ("地块6的仅后期缺测的像元总数是多少", "after_only_invalid_count"),
        ("宗地6两期均无效的像元总数量是多少", "both_invalid_count"),
        ("地块6的有效像元总数", "valid_count"),
        ("地块6的变化像元总数", "change_count"),
        ("地块6的增加像元总数", "increase_count"),
        ("地块6的减少像元总数", "decrease_count"),
        ("地块6的未变像元总数", "stable_count"),
    ],
)
def test_K03_02_K07_06_total_retains_the_requested_category(words, field):
    assert parcel_request(words) == {"parcel_id": "6", "zone_metric": field}


def test_K01_05_K07_06_K18_03_follow_the_suggested_total_without_a_loop(tmp_path):
    app, key, first = zone_map(tmp_path / "按提示追问.smartapp")
    reply = run(app, key, "地块6的前期无效像元总数是多少")["entries"][-1]
    assert "无效像元总数" in reply["answer"] and "parcelLookup" not in reply
    for words, phrase in [
        ("地块6的无效像元总数是多少", "2 个无效像元"),
        ("地块6的有效像元总数", "0 个有效像元"),
        ("地块6的变化像元总数", "没有有效像元"),
        ("地块5的变化像元总数", "1 个变化像元"),
        ("地块5的有效像元总数量是多少", "2 个有效像元"),
    ]:
        state = run(app, key, words)
        item = state["entries"][-1]
        assert state["current"] == first and not state["pending"]
        assert phrase in item["answer"] and "zoneCount" in item["parcelLookup"]
    for words in (
        "地块6的无效像元总数和变化像元总数",
        "地块6的无效像元总数是多少，阈值改成4",
        "地块6的前期缺测像元总数",
        "地块6的两期无效像元总数",
    ):
        state = run(app, key, words)
        assert state["current"] == first and "parcelLookup" not in state["entries"][-1]
