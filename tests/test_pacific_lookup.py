"""An existing project can contain a validly saved but discontinuous projection."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_pacific_review import saved
from test_pacific_seams import crossing
from test_parcel_lookup import parcel
from test_project_audit import check


@pytest.mark.parametrize("code", [3395, 3857])
def test_K07_06_K18_03_refuse_saved_measurements_in_interrupted_projection(tmp_path, code):
    path = tmp_path / "历史地块.smartapp"
    app, key, first, second = saved(path, code)
    before = app.db.read(key)
    for number in (1, 2):
        for measurement in (None, "area", "distance", "coverage_percent", "covered", "remaining"):
            result = parcel(app, key, parcel_id="0", version=number, measurement=measurement)
            assert result.error == "crs" and not result.result
            (notice,) = result.notices
            assert f"第 {number} 版" in notice and "180°" in notice and "重算" in notice
        source = parcel(app, key, parcel_id="0", version=number, identifier_source=True)
        assert source.error == "crs" and not source.result
    assert app.db.read(key) == before
    assert run(app, key, "撤销")["current"] == first
    recovered = Service(Project(path))
    assert run(recovered, key, "重做")["current"] == second
    assert check(recovered, key).result["pacificReview"] == [1, 2]


def test_K01_05_K07_06_K18_03_recheck_only_the_requested_version(tmp_path):
    app, key, _, _ = saved(tmp_path / "复核地块.smartapp")
    words = "源 EPSG:3832，计算投影 EPSG:3832，学校周边做500米缓冲区"
    fixed = run(app, key, words, crossing())["current"]
    assert fixed["version"] == 3
    for question in ["第1版的地块0的面积是多少", "第2版的地块0距离学校有多远"]:
        state = run(app, key, question)
        entry = state["entries"][-1]
        assert "180°" in entry["answer"] and "重算" in entry["answer"]
        assert "parcelLookup" not in entry and "4007491668" not in entry["answer"]
        assert state["current"] == fixed
    assert parcel(app, key, parcel_id="0", measurement="distance").result["row"]["distance"] == 0
    assert "10000" in run(app, key, "地块0的面积是多少")["entries"][-1]["answer"]
