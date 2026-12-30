"""A saved, rounded calibration may agree in the result and differ in the source."""

from unittest.mock import patch

from sa_agent.work import Service
from sa_tools import audit
from sa_tools.project import ChatPosition, Project
from sa_tools.registry import execute
from test_coefficient_history import issue
from test_grid_metadata import thermal
from test_lineage import run
from test_project_audit import check
from test_project_commit import snapshot


def prior(path):
    app = Service(Project(path))
    key = app.db.create()
    old = [thermal(v, scale=1, offset=2**53) for v in (90, 110)]
    record = execute("rs.change", {"band": 2, "threshold": 21}, old)
    assert not record.error and record.result["stats"]["area"] == 0
    # The second offset was rounded down in the earlier read. Retain its
    # original bytes alongside the old map and the original download.
    source = [old[0], thermal(110, scale=1, offset=2**53 + 1)]
    app.db.save(
        key,
        {"user": "标定复查样例，第 2 波段，阈值 21", "answer": "旧项目"},
        expected=ChatPosition(0, 0, None),
        files=source,
        output=record.result | {"notices": record.notices, "losses": record.losses, "demo": False},
        command="rs.change",
    )
    return app, key


def test_K18_03_K01_05_check_uses_the_version_selection_after_reopening(tmp_path):
    path = tmp_path / "切换波段.smartapp"
    app, key = prior(path)
    old = app.db.raster(key, 1, archive=True)
    second = run(app, key, "标题改为旧版结果")["current"]
    assert second["version"] == 2 and second["query"]["band"] == 2
    third = run(app, key, "比较两期影像，第 1 波段，阈值 1")["current"]
    assert third["version"] == 3 and third["query"]["band"] == 1
    assert run(app, key, "撤回")["current"] == second
    app = Service(Project(path))
    original = snapshot(app.db)
    expected = [{"version": i, **issue("pair", "offset", 2)} for i in (1, 2)]
    with patch.object(audit, "review_headers", wraps=audit.review_headers) as scan:
        assert check(app, key).result["rasterReview"] == expected
        assert scan.call_count == 2
    assert snapshot(app.db) == original
    reply = run(app, key, "核对本次对话")["entries"][-1]
    assert reply["audit"]["rasterReview"] == expected and len(reply["problems"]) == 2
    for i, problem in enumerate(reply["problems"], 1):
        assert all(s in problem for s in (f"第 {i} 版", "第 2 层", "偏移"))
        assert ".tif" not in problem and str(2**53) not in problem
    assert run(app, key, "重做")["current"] == third
    assert app.db.raster(key, 1, archive=True) == old
    assert check(app, key).result["rasterReview"] == expected
