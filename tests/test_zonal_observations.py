"""Unobserved parcels have distinct causes even when all change values are blank."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import pair
from test_lineage import run
from test_zonal import PARAMS, parcels

ASK = "比较两期影像，第1波段，阈值5，按地块统计变化面积，地块源EPSG:4547"


@pytest.mark.parametrize(
    "box,code,why",
    [
        ((40, -20, 60, 0), "outside_grid", "数据范围和投影"),
        ((1, -3, 3, -1), "no_center", "影像分辨率"),
        ((30, -10, 40, 0), "no_valid", "空值和掩膜"),
    ],
)
def test_RS_D04_K18_03_explain_empty_cells_without_substituting_whole_grid(tmp_path, box, code, why):
    app = Service(Project(tmp_path / "检查.smartapp"))
    state = run(app, app.db.create(), ASK, [*pair(), parcels([box])])
    (row,) = state["current"]["zonal"]["rows"]
    assert row["status"] == code and row["area"] is row["changedPercent"] is None
    answer = state["entries"][-1]["answer"]
    assert why in answer and "全图变化面积为 200 平方米" in answer
    assert answer.count("。") <= 3
    notes = "".join(state["entries"][-1]["notices"])
    assert "请勿按零变化处理" in notes and why in notes


def test_K18_03_shared_centres_and_multiple_reasons_remain_distinct():
    layer = parcels([(0, -10, 5, 0), (5, -10, 7, 0), (41, -10, 50, 0), (30, -10, 40, 0)])
    report = execute("rs.zonal", PARAMS, [layer, *pair()])
    assert not report.error
    assert [r["status"] for r in report.result["zonal"]["rows"]] == [
        "observed",
        "shared_only",
        "outside_grid",
        "no_valid",
    ]
    notes = "".join(report.notices)
    assert "空值和掩膜" in notes and "数据范围和投影" in notes and "相邻地块" in notes
    assert "影像分辨率" not in notes


def test_K18_03_partly_observed_parcel_does_not_imply_complete_coverage():
    partial = parcels([(-10, -10, 10, 0)])
    report = execute("rs.zonal", PARAMS, [partial, *pair()])
    assert report.result["zonal"]["partial"] == 1
    notes = "".join(report.notices)
    assert "影像仅覆盖" in notes and "勿将观测结果外推" in notes
    assert "请勿按零变化处理" not in notes
    unchanged = execute("rs.zonal", PARAMS, [*pair(), parcels([(20, -10, 30, 0)])])
    assert unchanged.result["zonal"]["inside"]["area"] == 0
    assert "请勿按零变化处理" not in str(unchanged.notices)
