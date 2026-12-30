"""A good digest must not hide an unusable interpretation from an earlier version."""

from sa_agent.work import Service
from sa_tools.project import Project
from test_historical_review import earlier
from test_lineage import run
from test_raster_nodata import raster
from test_raster_replacement import PROMPT, replacements


def test_K01_04_K01_05_K18_03_chat_distinguishes_content_and_meaning(tmp_path):
    path = tmp_path / "重开.smartapp"
    app, key = earlier(path)
    original = app.state(key)["current"]
    audited = run(app, key, "核对本次对话")
    assert audited["current"] == original
    audit = audited["entries"][-1]
    assert "摘要一致" in audit["answer"] and "复核" in audit["answer"]
    warnings = audit["problems"]
    assert len(warnings) == 2
    assert "第 1 版" in warnings[0] and "前期" in warnings[0] and "无数据值" in warnings[0]
    assert "第 1 版" in warnings[1] and "后期" in warnings[1] and "定位" in warnings[1]
    assert "隐私名称" not in str(audit) and "256" not in str(warnings)
    fixed = run(app, key, PROMPT, [raster(), replacements()[-1]])["current"]
    assert fixed["version"] == 2 and fixed["stats"]["area"] == 100
    app = Service(Project(path))
    review = run(app, key, "核对本次对话")
    assert review["current"] == fixed
    assert review["entries"][-1]["problems"] == warnings
    assert run(app, key, "撤销")["current"] == original
    assert run(app, key, "重做")["current"] == fixed


def test_K01_05_K18_03_good_metadata_keeps_regular_audit(tmp_path):
    service = Service(Project(tmp_path / "完整.smartapp"))
    key = service.db.create()
    run(service, key, PROMPT, [raster(), replacements()[-1]])
    entry = run(service, key, "核对本次对话")["entries"][-1]
    assert not entry.get("problems") and "rasterReview" not in entry["audit"]
    assert "摘要一致" in entry["answer"] and "复核" not in entry["answer"]
