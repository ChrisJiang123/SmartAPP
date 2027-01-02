"""Follow-up questions on increases, decreases and stable pixels."""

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
        ("地块5有几个减少像元", "5", "decrease_count"),
        ("地块5有多少个增加的像元", "5", "increase_count"),
        ("查询宗地“００5 A”的增加像元数", "００5 A", "increase_count"),
        ("05号地块的未变像元数量是多少", "05", "stable_count"),
        ("请查看编号为南湾的地块有多少个不变像元", "南湾", "stable_count"),
        ("地块０５的减少像元有几个", "０５", "decrease_count"),
        ("地块5有多少个没有变化的像元", "5", "stable_count"),
    ],
)
def test_K03_02_K07_06_read_one_class_for_the_exact_identifier(text, name, metric):
    assert parcel_request(text) == {"parcel_id": name, "zone_metric": metric}


def test_K03_02_K07_06_K18_03_keep_labels_and_version_after_reopening(tmp_path):
    path = tmp_path / "查分类.smartapp"
    app, key, first = zone_map(path)
    for text, wanted in [
        ("地块5有几个减少像元", "1 个减少像元"),
        ("地块5的增加像元数是多少", "0 个增加像元"),
        ("地块5有几个不变像元", "1 个未变像元"),
        ("地块2的未变像元数", "1 个未变像元"),
        ("地块0有多少个未变像元", "没有有效像元"),
        ("地块3有几个减少像元", "边界"),
        ("地块4的增加像元数", "范围外"),
    ]:
        state = run(app, key, text)
        entry = state["entries"][-1]
        assert state["current"] == first and wanted in entry["answer"]
        assert "zoneCount" in entry["parcelLookup"]
        assert "平方米" not in entry["answer"] and "距离" not in entry["answer"]
    latest = run(app, key, "阈值改成4")["current"]
    entry = run(app, key, "地块5的增加像元数是多少")["entries"][-1]
    assert "1 个增加像元" in entry["answer"]
    past = run(app, key, "第1版地块5的增加像元数是多少")["entries"][-1]
    assert "0 个增加像元" in past["answer"] and past["parcelLookup"]["version"] == 1
    again = Service(Project(path)).state(key, strict_result=True)
    assert again["current"] == latest and again["entries"][-1] == past


def test_K07_03_K07_06_no_unrequested_edit_or_ambiguous_classes(tmp_path):
    app, key, original = zone_map(tmp_path / "不要合计.smartapp")
    for text in [
        "地块5的增加像元和减少像元数",
        "地块5有几个减少像元并把阈值改成4",
        "地块5的增加像元数是多少平方米",
        "地块5的未变像元占比",
    ]:
        state = run(app, key, text)
        entry = state["entries"][-1]
        assert state["current"] == original and "parcelLookup" not in entry
        assert "请一次只问" in entry["answer"]
    response = run(app, key, "地块500m的减少像元数是多少")
    assert "编号放在引号里" in response["entries"][-1]["answer"]
    unstamped(app, key, lambda data: original_layout(data, drawings=False))
    answer = run(app, key, "宗地5的减少像元数是多少")["entries"][-1]["answer"]
    assert "1 个减少像元" in answer and "仅能核对明细" in answer
