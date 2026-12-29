"""The first result must answer the requested area, especially for partial zonal coverage."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_zonal import parcels

ASK = "比较两期影像，第1波段，阈值5"


@pytest.mark.parametrize(
    "box,area,lead",
    [
        ((0, -20, 10, 0), 100, "地块内变化面积为 100 平方米"),
        ((20, -10, 30, 0), 0, "地块内变化面积为 0 平方米"),
        ((30, -10, 40, 0), None, "地块内没有两期都有效的像元"),
    ],
)
def test_K18_03_K07_03_area_scope_and_missing_observations(tmp_path, box, area, lead):
    app = Service(Project(tmp_path / "范围.smartapp"))
    k = app.db.create()
    files = [parcels([box]), *pair()]
    first = run(app, k, ASK + "，按地块统计变化面积，地块源EPSG:4547", files)
    selected = first["current"]["zonal"]["inside"]
    assert selected["area"] == area and first["current"]["stats"]["area"] == 200
    entry = first["entries"][-1]
    assert entry["answer"].startswith(lead) and "全图变化面积为 200 平方米" in entry["answer"]
    assert entry["answer"].count("。") <= 3
    if area is None:
        assert "0 平方米" not in entry["answer"].split("。")[0]
    else:
        assert "增加" in entry["answer"] and "减少" in entry["answer"]
    assert any("前期.tif" in line and "后期.tif" in line for line in entry["notices"])
    updated = run(app, k, "阈值改成6")
    assert "全图变化面积为 0 平方米" in updated["entries"][-1]["answer"]
    assert run(app, k, "撤销")["current"] == first["current"]


def test_K18_03_K07_03_area_first_with_file_names_and_direction_in_steps(tmp_path):
    app = Service(Project(tmp_path / "全图.smartapp"))
    k = app.db.create()
    files = pair()
    files[0].name = "前期。" * 10 + ".tif"
    state = run(app, k, ASK, files)
    row = state["entries"][-1]
    assert row["answer"].startswith("全图变化面积为 200 平方米")
    assert row["answer"].count("。") <= 3 and files[0].name not in row["answer"]
    for value in ("增加 1 个像元", "减少 1 个", "未变 3 个", "排除 3 个"):
        assert value in row["answer"]
    details = "".join(row["notices"])
    assert files[0].name in details and "后期减前期" in details and "第 1 层" in details
