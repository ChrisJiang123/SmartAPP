"""Distinguish either date, just one date and simultaneous missing observations."""

import pytest
from sa_agent.point_request import parcel_request
from sa_agent.work import Service
from sa_tools.project import Project
from test_legacy_zone_rows import unstamped
from test_legacy_zone_totals import original_layout
from test_lineage import run
from test_zonal_lookup import zone_map


@pytest.mark.parametrize(
    "text,name,metric",
    [
        ("地块6有几个无效像元", "6", "invalid_count"),
        ("地块０６的缺测像元有几个", "０６", "invalid_count"),
        ("查询宗地“０6 A”的仅前期无效像元数", "０6 A", "before_only_invalid_count"),
        ("06号地块的仅后期无效像元数量是多少", "06", "after_only_invalid_count"),
        ("请查看编号为南湾的地块有多少个两期均无效的像元", "南湾", "both_invalid_count"),
        ("地块6有几个两期都缺测的像元", "6", "both_invalid_count"),
    ],
)
def test_K03_02_K07_06_invalid_reason_for_a_single_identifier(text, name, metric):
    assert parcel_request(text) == {"parcel_id": name, "zone_metric": metric}


def test_K03_02_K07_06_K18_03_preserve_the_disjoint_counts_and_version(tmp_path):
    path = tmp_path / "哪一期无效.smartapp"
    app, key, first = zone_map(path)
    for text, wanted in [
        ("地块6有几个无效像元", "2 个无效像元"),
        ("地块6有多少个仅前期无效的像元", "1 个仅前期无效的像元"),
        ("地块6有多少个仅后期无效的像元", "1 个仅后期无效的像元"),
        ("地块6有几个两期都无效的像元", "0 个两期都无效的像元"),
        ("地块0有几个无效像元", "1 个无效像元"),
        ("地块0的仅前期无效像元数", "0 个仅前期无效的像元"),
        ("地块5的无效像元数是多少", "0 个无效像元"),
        ("地块1的缺测像元数", "没有像元中心"),
        ("地块3有几个无效像元", "边界"),
        ("地块4的两期均无效像元数", "范围外"),
    ]:
        state = run(app, key, text)
        entry = state["entries"][-1]
        assert state["current"] == first and wanted in entry["answer"]
        assert "zoneCount" in entry["parcelLookup"]
        assert "变化面积" not in entry["answer"] and "距离" not in entry["answer"]
    latest = run(app, key, "阈值改成4")["current"]
    past = run(app, key, "第1版地块0有几个两期都无效的像元")["entries"][-1]
    assert "1 个两期都无效的像元" in past["answer"] and past["parcelLookup"]["version"] == 1
    again = Service(Project(path)).state(key, strict_result=True)
    assert again["current"] == latest and again["entries"][-1] == past


def test_K07_03_K07_06_keep_ambiguous_questions_out_of_edits(tmp_path):
    app, key, original = zone_map(tmp_path / "分开问.smartapp")
    for text in [
        "地块6的无效像元和有效像元数",
        "地块6有几个无效像元并把阈值改成4",
        "地块6的前期无效像元数是多少",
        "地块6的后期缺测像元数",
        "地块6有几个两期无效像元",
        "地块6的无效像元占比",
    ]:
        state = run(app, key, text)
        entry = state["entries"][-1]
        assert state["current"] == original and "parcelLookup" not in entry
        assert "请一次只问" in entry["answer"]
    response = run(app, key, "地块500m的无效像元数是多少")
    assert "编号放在引号里" in response["entries"][-1]["answer"]
    unstamped(app, key, lambda z: original_layout(z, drawings=False))
    answer = run(app, key, "宗地6的缺测像元数是多少")["entries"][-1]["answer"]
    assert "2 个无效像元" in answer and "仅能核对明细" in answer
