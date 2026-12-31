"""Ask about one denominator. A coverage fraction is not a filter or an edit."""

import json

import pytest
from test_archive_area_loss import boundary, saved, strip
from test_lineage import run
from test_parcel_lookup import mapped
from test_zonal_lookup import zone_map


@pytest.mark.parametrize(
    "word",
    [
        "地块0的覆盖率是多少",
        "请查询地块 0 的覆盖比例是多少？",
        "帮我查一下第 1 版的地块编号0的覆盖率",
        "宗地0覆盖率有多少",
        "地块0被覆盖了百分之多少",
        "地块0覆盖了百分之多少",
        "查看地块0的覆盖比例",
        "第1版的地块0的缓冲区覆盖率是多少",
    ],
)
def test_K07_06_K18_03_ask_about_one_parcel_percent(tmp_path, word):
    app, key, first = saved(tmp_path / "一块地.smartapp", boundary(strip(9.5, 1, 1)))
    response = run(app, key, word)
    result = response["entries"][-1]
    assert response["current"] == first and not response["pending"]
    assert "第 1 版的地块“0”" in result["answer"] and "覆盖率约为 50%" in result["answer"]
    assert "整块面积" in result["answer"] and "仍有部分未覆盖" in result["answer"]
    assert result["parcelLookup"]["coveragePercent"] == 50 and result["notices"] == []


@pytest.mark.parametrize(
    "start,expected",
    [
        (9, "覆盖率为 100%"),
        (10, "覆盖率为 0%"),
        (9 + 1 / 262144, "覆盖率约为 99.9996%"),
        (10 - 1 / 262144, "覆盖率约为 0.00038147%"),
        (9 + 1 / 2**25, "覆盖率约为 99.99999701976776%"),
    ],
)
def test_K07_06_K18_03_never_round_partial_to_the_endpoint(tmp_path, start, expected):
    inputs = boundary(strip(start, 1, 256))
    raw = json.loads(inputs[1].content)
    raw["features"][0]["id"] = "西  １ 800米"
    inputs[1].content = json.dumps(raw)
    app, key, first = saved(tmp_path / "百分数.smartapp", inputs)
    response = run(app, key, "地块“西  １ 800米”的覆盖率是多少")
    item = response["entries"][-1]
    assert expected in item["answer"] and item["parcelLookup"]["id"] == "西  １ 800米"
    assert response["current"] == first
    assert ("仍有部分未覆盖" in item["answer"]) == (9 < start < 10)


def test_K07_03_K18_03_reject_missing_scope_and_edits(tmp_path):
    app, key, first = saved(tmp_path / "条件.smartapp", boundary(strip(9.5, 1, 1)))
    for word in [
        "地块0的影像覆盖率是多少",
        "地块0的未覆盖率是多少",
        "地块0和地块1的覆盖率",
        "地块0的覆盖率超过50%吗",
        "地块0覆盖率是多少，改成20米",
        "地块0覆盖率是多少亩",
        "地块800米覆盖了百分之多少",
        "地块800m的覆盖率",
    ]:
        result = run(app, key, word)
        assert result["current"] == first and not result["pending"]
        assert "parcelLookup" not in result["entries"][-1]
    assert "地块编号" in run(app, key, "地块800米的覆盖率")["entries"][-1]["answer"]
    app, key, _ = mapped(tmp_path / "周边.smartapp")
    assert "缓冲区" in run(app, key, "地块0的覆盖率是多少")["entries"][-1]["answer"]
    app, key, _ = zone_map(tmp_path / "影像.smartapp")
    message = run(app, key, "地块0的覆盖率是多少")["entries"][-1]["answer"]
    assert "影像" in message and "缓冲区" in message and "%" not in message
