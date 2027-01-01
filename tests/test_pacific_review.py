"""Rebuild pre-fix, connected Pacific edges in a temporary project."""

from unittest.mock import patch

import pytest
from sa_agent.work import Service
from sa_data import parcels
from sa_tools.project import Project
from test_gis import box, layer
from test_lineage import run
from test_pacific_seams import DATE_LINE, crossing
from test_project_audit import check
from test_radius_history import earlier_distance


def saved(path, code=3395, *, mixed=False):
    if mixed:
        app, key = earlier_distance(path, mixed=True)
    else:
        app = Service(Project(path))
        key = app.db.create()
    # Only the new connectivity guard was absent in the earlier version.
    # Serialize through the usual command, attachment and history paths.
    with patch.object(parcels, "_check_pacific_edges", return_value=None):
        request = f"源 EPSG:3832，计算投影 EPSG:{code}，学校周边做500米缓冲区"
        first = run(app, key, request, crossing())["current"]
        assert first["area"] > 4000000000 and first["rows"][0]["distance"] == 30
        second = run(app, key, "把标题改成学校周边")["current"]
        assert second["version"] == first["version"] + 1
    return app, key, first, second


@pytest.mark.parametrize("code", [3395, 3857])
def test_K01_05_K18_03_read_pacific_inputs_after_undo_and_reopen(tmp_path, code):
    path = tmp_path / "跨经线.smartapp"
    app, key, first, second = saved(path, code)
    assert run(app, key, "撤销")["current"] == first
    app = Service(Project(path))
    audit = check(app, key)
    assert audit.outcome == "unchanged" and audit.result["pacificReview"] == [1, 2]
    current = run(app, key, "核对本次对话")
    assert current["current"] == first
    entry = current["entries"][-1]
    assert "180°" in entry["answer"] and "复核" in entry["answer"]
    assert all(f"第 {i} 版" in v and "连线" in v for i, v in enumerate(entry["problems"], 1))
    assert len(entry["problems"]) == 2
    assert run(app, key, "重做")["current"] == second
    assert check(Service(Project(path)), key).result["pacificReview"] == [1, 2]


def test_K01_05_K18_03_existing_reviews_survive_pacific_foreground(tmp_path):
    app, key, _, _ = saved(tmp_path / "多类核对.smartapp", mixed=True)
    entry = run(app, key, "核对本次对话")["entries"][-1]
    assert entry["audit"]["rasterReview"]
    assert entry["audit"]["radiusReview"] == [2]
    assert entry["audit"]["pacificReview"] == [3, 4]
    assert all(x in entry["answer"] for x in ["投影", "距离", "影像"])
    assert len(entry["problems"]) == len(entry["audit"]["rasterReview"]) + 3


def test_K01_05_K18_03_separate_islands_and_continuous_grid_do_not_warn(tmp_path):
    app = Service(Project(tmp_path / "独立岛屿.smartapp"))
    key = app.db.create()
    request = "源 EPSG:3832，计算投影 EPSG:3395，学校周边做500米缓冲区"
    sites = crossing()[:1]
    areas = layer("地块", "MultiPolygon", [[box(DATE_LINE - 120), box(DATE_LINE + 20)]], 3832)
    assert run(app, key, request, sites + [areas])["current"]["version"] == 1
    assert run(app, key, request.replace("3395", "3832"), crossing())["current"]["version"] == 2
    audit = check(app, key)
    assert not audit.error and audit.result["versions"] == 2 and "pacificReview" not in audit.result
