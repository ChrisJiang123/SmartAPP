"""Single-field answers belong to one version and the original map remains unchanged."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_parcel_lookup import BUFFER, mapped, parcel


def test_K01_04_K07_06_K11_03_preserve_measurements_across_versions(tmp_path):
    original = tmp_path / "覆盖范围.smartapp"
    app, key, first = mapped(original, BUFFER)
    second = run(app, key, "改成400米")["current"]
    assert second["version"] == 2 and second["count"] == 0
    clone = shutil.copytree(original, tmp_path / "复核项目.smartapp")
    other = Service(Project(clone))
    for text, version, area in [
        ("第1版的地块0的覆盖面积是多少", 1, 10000),
        ("地块0的覆盖面积是多少", 2, 0),
    ]:
        state = run(other, key, text)
        assert state["current"] == second
        lookup = state["entries"][-1]["parcelLookup"]
        assert lookup["version"] == version and lookup["row"]["covered"] == area
        assert lookup == parcel(other, key, version=version, parcel_id="0", measurement="covered").result
    assert run(other, key, "撤销")["current"] == first
    again = run(other, key, "地块0的未覆盖面积是多少")
    assert again["current"] == first and again["entries"][-1]["parcelLookup"]["row"]["remaining"] == 0
    assert run(other, key, "重做")["current"] == second
    assert len(app.db.read(key)["entries"]) == 2


def test_K07_06_K11_03_pending_input_and_excluded_side(tmp_path):
    original = tmp_path / "待补阈值.smartapp"
    app, key, _ = mapped(original, BUFFER)
    east = run(app, key, "只看东边")["current"]
    assert east["version"] == 2
    excluded = run(app, key, "地块2的覆盖面积是多少")["entries"][-1]
    assert "没有列入" in excluded["answer"] and "平方米" not in excluded["answer"]
    waiting = run(app, key, "比较两期影像，第1波段", pair())
    assert waiting["pending"]
    previous = run(app, key, "第1版的地块2的覆盖面积是多少")
    assert previous["current"] == east and previous["pending"] == waiting["pending"]
    assert previous["entries"][-1]["parcelLookup"]["row"]["covered"] == 0
    result = run(Service(Project(original)), key, "阈值5")["current"]
    assert result["analysis"] == "change" and result["origins"]["band"]["turn"] == 4
