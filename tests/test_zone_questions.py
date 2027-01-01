"""A rate question names a single parcel and keeps the current map."""

import pytest
from sa_agent.point_request import parcel_request
from sa_agent.work import Service
from sa_data.zonal import pixel_percent
from sa_spec import zh
from sa_tools.project import Project
from test_change import pair
from test_legacy_zone_rows import unstamped
from test_legacy_zone_totals import original_layout
from test_lineage import run
from test_parcel_lookup import BUFFER, mapped
from test_zonal import parcels
from test_zonal_lookup import ZONAL_ASK, zone_map


@pytest.mark.parametrize(
    "question,label,field",
    [
        ("地块5的变化率是多少", "5", "change_percent"),
        ("请查一下宗地编号为０５的有效像元变化率", "０５", "change_percent"),
        ("编号是西山的地块变化像元占比是多少？", "西山", "change_percent"),
        ("查看地块“005 A”的有效像元占比", "005 A", "valid_percent"),
        ("第05号地块的有效像元比例有多少", "05", "valid_percent"),
        ('帮我查询宗地"南  区"的有效像元占百分之多少', "南  区", "valid_percent"),
    ],
)
def test_K03_02_K07_06_explicit_zone_metric(question, label, field):
    assert parcel_request(question) == {"parcel_id": label, "zone_metric": field}


@pytest.mark.parametrize(
    "text",
    [
        "地块5的变化面积占比是多少",
        "地块0和5的变化率是多少",
        "地块5的变化率和有效像元占比",
        "地块500m的有效像元占比",
        "全部地块的变化率",
        "地块5的变化率是多少亩",
        "查看第0版的地块5的有效像元占比",
    ],
)
def test_K03_02_K07_06_do_not_guess_the_denominator(text):
    assert parcel_request(text) is None


def test_K01_05_K03_01_K07_06_K18_03_reopen_rate_at_another_version(tmp_path):
    path = tmp_path / "比例复查.smartapp"
    app, key, first = zone_map(path)
    second = run(app, key, "把标题改成复查")["current"]
    assert second["version"] == 2
    response = run(app, key, "查看第1版的地块5的变化像元占比")
    entry = response["entries"][-1]
    assert response["current"] == second and entry["parcelLookup"]["version"] == 1
    assert "第 1 版的地块“5”" in entry["answer"]
    assert "2 个有效像元" in entry["answer"] and "1 个发生变化" in entry["answer"]
    assert "变化率为 50%" in entry["answer"]
    assert run(app, key, "撤回")["current"] == first
    entry = run(app, key, "地块5的有效像元占比是多少")["entries"][-1]
    assert "2 个像元" in entry["answer"] and "有效像元占比为 100%" in entry["answer"]
    again = Service(Project(path))
    assert again.state(key, strict_result=True)["entries"][-1] == entry
    assert run(again, key, "重做")["current"] == second
    assert "已核对本次对话" in run(again, key, "核对本次对话")["entries"][-1]["answer"]


def test_K07_06_K18_03_keep_the_reason_for_missing_rates(tmp_path):
    app, key, _ = zone_map(tmp_path / "零分母.smartapp")
    unstamped(app, key, lambda z: original_layout(z, drawings=False))
    for label, why in [(0, "没有有效像元"), (1, "没有像元中心"), (3, "边界"), (4, "影像范围外")]:
        for metric in ("变化率", "有效像元占比"):
            entry = run(app, key, f"地块{label}的{metric}是多少")["entries"][-1]
            answer = entry["answer"]
            assert metric in answer and "变化面积" not in answer
            if label == 0 and metric == "有效像元占比":
                assert "有效像元占比为 0%" in answer
            else:
                assert why in answer and "%" not in answer
    answer = run(app, key, "地块2的变化率是多少")["entries"][-1]["answer"]
    assert "变化率为 0%" in answer and "仅能核对明细" in answer


def test_K07_06_K18_03_partial_image_reports_actual_pixel_ratio(tmp_path):
    app = Service(Project(tmp_path / "影像局部.smartapp"))
    key = app.db.create()
    latest = run(app, key, ZONAL_ASK, [*pair(), parcels([(-5, -20, 40, 0)])])["current"]
    for what, result in [("变化率", "40%"), ("有效像元占比", "62.5%")]:
        response = run(app, key, f"地块0的{what}是多少")
        assert response["current"] == latest
        answer = response["entries"][-1]["answer"]
        assert result in answer and "只覆盖了部分地块" in answer


def test_K03_02_K07_06_buffer_coverage_and_distance_keep_their_meaning(tmp_path):
    app, key, first = mapped(tmp_path / "缓冲区.smartapp", BUFFER)
    result = run(app, key, "地块0的变化率是多少")
    assert result["current"] == first and "两期影像" in result["entries"][-1]["answer"]
    assert "parcelLookup" not in result["entries"][-1]
    assert parcel_request("地块0的覆盖率是多少") == {"parcel_id": "0", "measurement": "coverage_percent"}
    assert parcel_request("地块0的变化面积是多少") == {"parcel_id": "0", "change_only": True}


@pytest.mark.parametrize(
    "count,total,wording",
    [
        (1, 3, "为 33.333333%"),
        (1, 500000000, "小于 0.000001%"),
        (499999999, 500000000, "大于 99.999999%"),
    ],
)
def test_K07_06_K18_03_rounded_ratios_never_imply_complete_coverage(count, total, wording):
    computed = pixel_percent(count, total)
    for field in ("change_percent", "valid_percent"):
        assert wording in zh.zone_rate("observed", field, count, total, computed)
