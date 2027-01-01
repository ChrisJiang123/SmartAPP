"""Pixel counts belong to the named parcel, not the whole image."""

import pytest
from sa_agent.point_request import parcel_request
from sa_agent.work import Service
from sa_tools.project import Project
from test_legacy_zone_rows import unstamped
from test_legacy_zone_totals import original_layout
from test_lineage import run
from test_zonal_lookup import zone_map


@pytest.mark.parametrize(
    "phrase,name,field",
    [
        ("地块5有几个变化像元", "5", "change_count"),
        ("第05号地块的变化像元数是多少", "05", "change_count"),
        ("请查宗地０５的变化像元数量", "０５", "change_count"),
        ("编号为西山的地块有多少个有效像元", "西山", "valid_count"),
        ("查看地块“05 A”的有效像元数", "05 A", "valid_count"),
        ('查询地块编号为"０５  A"的有效像元有几个？', "０５  A", "valid_count"),
    ],
)
def test_K03_02_K07_06_parse_only_one_observation(phrase, name, field):
    assert parcel_request(phrase) == {"parcel_id": name, "zone_metric": field}


def test_K01_05_K07_06_K18_03_answer_in_pixels_without_area_or_distance(tmp_path):
    path = tmp_path / "像元数.smartapp"
    app, key, first = zone_map(path)
    for question, phrase in (
        ("地块5有几个变化像元", "1 个变化像元"),
        ("地块5有几个有效像元", "2 个有效像元"),
        ("地块0的有效像元数是多少", "0 个有效像元"),
        ("地块0的变化像元数是多少", "没有有效像元"),
        ("地块1的变化像元数是多少", "没有像元中心"),
        ("地块2的变化像元数是多少", "0 个变化像元"),
        ("地块3有几个有效像元", "边界"),
        ("地块4有几个变化像元", "影像范围外"),
    ):
        response = run(app, key, question)
        entry = response["entries"][-1]
        assert first == response["current"] and phrase in entry["answer"]
        assert "平方米" not in entry["answer"] and "距离" not in entry["answer"]
        assert "zoneCount" in entry["parcelLookup"]
    latest = run(app, key, "阈值改成4")["current"]
    entry = run(app, key, "查询第1版的地块2的变化面积是多少")["entries"][-1]
    assert "变化面积为 0" in entry["answer"] and entry["parcelLookup"]["version"] == 1
    entry = run(app, key, "请查看第1版地块5的变化像元数")["entries"][-1]
    assert entry["parcelLookup"]["zoneCount"]["count"] == 1
    again = Service(Project(path)).state(key, strict_result=True)
    assert again["entries"][-1] == entry and again["current"] == latest


def test_K03_02_K07_03_K07_06_avoid_inventing_a_denominator_or_distance(tmp_path):
    app, key, original = zone_map(tmp_path / "分母.smartapp")
    for phrase in (
        "地块0的变化率和有效像元占比",
        "地块5的变化面积占比是多少",
        "地块0的变化率是多少亩",
        "地块0的有效像元数和变化像元数",
        "地块0有多少个变化像元并把阈值改成4",
    ):
        response = run(app, key, phrase)
        assert response["current"] == original
        entry = response["entries"][-1]
        assert "parcelLookup" not in entry and "距离" not in entry["answer"]
        assert "变化率" in entry["answer"] and "有效像元" in entry["answer"]
    for line in ["地块500m的有效像元占比", "地块500m的变化像元数是多少"]:
        response = run(app, key, line)
        assert response["current"] == original and "编号放在引号里" in response["entries"][-1]["answer"]
    response = run(app, key, "地块“500m”的变化像元数是多少")
    assert "完全相同的地块编号" in response["entries"][-1]["answer"]


def test_K03_01_K07_06_tables_without_outlines_keep_their_counts(tmp_path):
    app, key, _ = zone_map(tmp_path / "无绘图.smartapp")
    unstamped(app, key, lambda data: original_layout(data, drawings=False))
    answer = run(app, key, "地块5的变化像元数是多少")["entries"][-1]["answer"]
    assert "1 个变化像元" in answer and "仅能核对明细" in answer
