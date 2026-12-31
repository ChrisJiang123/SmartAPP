"""A valid source key need not have any geometry inside the image."""

from copy import deepcopy

from sa_tools.project import ProjectRef
from test_lineage import run
from test_parcel_lookup import parcel
from test_zonal_lookup import zone_map


def test_K07_06_K07_16_K18_03_a_known_parcel_outside_the_image_has_no_location(tmp_path):
    app, key, first = zone_map(tmp_path / "没有裁剪图形.smartapp")
    answer = parcel(app, key, parcel_id="4", identifier_source=True)
    assert answer.result["zone"]["status"] == "outside_grid"
    assert not answer.result["mapped"] and answer.result["identifierSource"]["feature"] == 3
    assert "影像范围外" in "".join(answer.notices)
    state = run(app, key, "4号地块的编号取自哪一列")
    assert state["current"] == first and not state["pending"]
    item = state["entries"][-1]
    assert item["notices"] == answer.notices and "图上没有轮廓" in item["answer"]
    assert "第 3 个要素" in item["answer"] and "变化面积" not in item["answer"]
    assert item["answer"].count("。") <= 3
    for identifier in ["0", "2", "3", "5"]:
        entry = run(app, key, f"地块{identifier}的编号从哪来")["entries"][-1]
        assert entry["parcelLookup"]["mapped"]
        assert "图上没有轮廓" not in entry["answer"] and "变化面积" not in entry["answer"]
    assert "影像范围外" in run(app, key, "4号地块的变化面积是多少")["entries"][-1]["answer"]


def test_K07_06_K07_16_legacy_table_only_is_not_outside(tmp_path, monkeypatch):
    app, key, first = zone_map(tmp_path / "只有分区表.smartapp")
    saved = ProjectRef.checked_version

    def table_only(self, num):
        version, data, files = saved(self, num)
        old = deepcopy(data)
        old["zonal"].pop("parcels")
        return version, old, files

    monkeypatch.setattr(ProjectRef, "checked_version", table_only)
    result = parcel(app, key, parcel_id="2", identifier_source=True)
    assert not result.result["mapped"] and result.result["zone"]["status"] == "observed"
    assert "仅能核对明细" in "".join(result.notices)
    assert "影像范围外" not in "".join(result.notices)
    assert "影像范围外" in "".join(parcel(app, key, parcel_id="4", identifier_source=True).notices)
    assert app.db.read(key)["current"] == first
