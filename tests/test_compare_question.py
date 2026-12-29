"""A grid question is read-only. It does not select a band or accept a threshold."""

import pytest
from sa_agent.change import inspection_request
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import pair
from test_lineage import run
from test_ndvi import scene
from test_pair_grid import misaligned
from test_raster_memory import plane


@pytest.mark.parametrize(
    "words",
    [
        "这两张图能不能比较？",
        "这两幅影像能直接做差吗",
        "两期影像可以对比吗？",
        "前后两期栅格能否直接比较",
        "请检查一下两期影像的网格",
        "核对两期影像",
    ],
)
def test_K07_03_K18_03_grid_question_without_assumed_band(tmp_path, words, monkeypatch):
    def reject(*args, **kwargs):
        pytest.fail("no pixels and no single-band calibration")

    monkeypatch.setattr("sa_data.change.read_band", reject)
    monkeypatch.setattr("sa_data.change.calibration", reject)
    svc = Service(Project(tmp_path / "网格.smartapp"))
    imgs = [plane(12, 9, 3), plane(12, 9, 7, 2)]
    state = run(svc, svc.db.create(), words, imgs)
    row = state["entries"][-1]
    assert not state["current"] and state["pending"]
    assert "网格一致" in row["answer"] and "未读取像元" in row["answer"]
    assert "前期有 3 层，后期有 7 层" in row["answer"] and "尚未核对" in row["answer"]
    assert "定标" in row["answer"] and "层数" in row["steps"][-1]
    assert "checkedBand" not in row and row["pairPending"] == {"needPairValues": True}
    assert not row.get("pendingOrigins")


def test_K07_03_K18_03_after_grid_check_reopen_and_supply_both(tmp_path):
    path = tmp_path / "追问.smartapp"
    svc = Service(Project(path))
    key = svc.db.create()
    run(svc, key, "这两张图能不能比较", pair())
    svc = Service(Project(path))
    assert not run(svc, key, "阈值５")["current"]
    result = run(svc, key, "第１层")["current"]
    assert result["version"] == 1 and result["count"] == 2
    assert result["origins"]["band"]["quote"] == "第１层"
    assert result["origins"]["threshold"]["turn"] == 2
    assert run(svc, key, "两期影像能比较吗？")["current"] == result


def test_K18_03_grid_mismatch_and_band_calibration_reported_separately(tmp_path):
    svc = Service(Project(tmp_path / "只读.smartapp"))
    bad = run(svc, svc.db.create(), "两期影像能比较吗？", misaligned())
    assert not bad["current"] and not bad["entries"][-1].get("pairPending")
    assert (
        bad["entries"][-1]["problems"]
        == execute("rs.check_pair", {"grid_only": True}, misaligned()).notices
    )
    files = [scene(calibration=((1, 3), (2, 0))), scene(calibration=((2, -4), (2, 0)))]
    key = svc.db.create()
    assert "尚未核对" in run(svc, key, "两期影像能比较吗？", files)["entries"][-1]["answer"]
    wrong = run(svc, key, "第1波段")
    assert not wrong["current"] and "比例" in str(wrong["entries"][-1]["problems"])
    good = run(svc, key, "第2波段，阈值5")["current"]
    assert good["query"]["band"] == 2 and good["origins"]["band"]["turn"] == 3


@pytest.mark.parametrize(
    "phrase",
    [
        "两期影像第1.5波段能比较吗",
        "这两张图不对齐也能比较吗",
        "检查两期影像，阈值5",
        "两期影像能比较吗，按宗地统计",
        "核对两期影像第0层",
    ],
)
def test_K18_03_do_not_strip_requested_operations(phrase):
    assert inspection_request(phrase) is None


@pytest.mark.parametrize("previous", ["比较两期影像，第1波段", "核对两期影像第1波段"])
def test_K07_03_rechecking_grid_does_not_replace_previous_band_origin(tmp_path, previous):
    svc = Service(Project(tmp_path / "核查.smartapp"))
    key = svc.db.create()
    run(svc, key, previous, pair())
    checked = run(svc, key, "核对两期影像的网格")
    assert not checked["current"] and "网格一致" in checked["entries"][-1]["answer"]
    saved = run(svc, key, "阈值５")["current"]
    assert saved["origins"]["band"]["turn"] == 1
    assert saved["origins"]["threshold"]["turn"] == 3
    replaced = run(svc, key, "这两幅影像可以比较吗", [plane(15, 11, 3), plane(15, 11, 2, 1)])
    assert replaced["current"] == saved
    new = run(svc, key, "阈值５")
    assert new["current"] == saved and "要比较哪个波段" in new["entries"][-1]["answer"]
    changed = run(svc, key, "第2层")["current"]
    assert changed["origins"]["band"]["turn"] == 6 and changed["origins"]["threshold"]["turn"] == 5
