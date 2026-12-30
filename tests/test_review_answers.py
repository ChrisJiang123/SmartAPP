"""Keep the reason for an old map warning visible while preserving the full audit record."""

import pytest
from test_historical_review import earlier
from test_integer_audit import prior
from test_lineage import run
from test_project_audit import check
from test_raster_nodata import raster
from test_raster_replacement import PROMPT, replacements


@pytest.mark.parametrize("setup", [earlier, prior])
def test_K01_05_K11_04_K18_03_review_starts_with_the_warning_and_keeps_detail(tmp_path, setup):
    service, key = setup(tmp_path / "复查用语.smartapp")
    expected = check(service, key).result
    state = run(service, key, "核对本次对话")
    notice = state["entries"][-1]
    assert notice["audit"] == expected
    assert notice["answer"].startswith("部分旧版影像需复核")
    assert 1 <= notice["answer"].count("。") <= 3
    assert "摘要一致" in notice["answer"] and "1 个早期版本" in notice["answer"]
    assert "重新计算" in notice["answer"] and "1 个版本" in notice["answer"]
    assert "0 份地块文件" not in notice["answer"]
    assert len(notice["problems"]) == len(expected["rasterReview"])
    assert notice["steps"]
    details = "".join(notice["notices"])
    assert "1 批共 2 份输入文件" in details
    assert "1 份影像" in details and "摘要一致" in details
    assert "原件.tif" not in details and "隐私名称" not in details


def test_K01_05_K11_04_current_review_does_not_repeat_a_previous_warning(tmp_path):
    service, _ = prior(tmp_path / "另一个对话.smartapp")
    key = service.db.create()
    run(service, key, PROMPT, [raster(), replacements()[-1]])
    checked = run(service, key, "核对本次对话")["entries"][-1]
    assert "复核" not in checked["answer"] and "1 份影像" in checked["answer"]
    assert "摘要一致" in checked["answer"] and not checked.get("problems")
    assert checked["answer"].count("。") <= 3
