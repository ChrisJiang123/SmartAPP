"""A finding belongs to one dataset, layer and threshold, across title-only revisions."""

import hashlib
from unittest.mock import patch

from sa_agent.work import Service
from sa_tools import audit
from sa_tools.project import ChatPosition, Project
from sa_tools.registry import execute
from test_lineage import run
from test_project_audit import check
from test_project_commit import snapshot
from test_scale_threshold import scaled_pair
from test_threshold_history import finding


def previous(path, *, prompt="比较两期影像，第 1 波段，阈值 1"):
    app = Service(Project(path))
    key = app.db.create()
    # The original text rounded to 1 in the old computation. Store the raw
    # TIFFs alongside the map produced using that rounded value.
    record = execute("rs.change", {"band": 1, "threshold": 1}, scaled_pair(1, "1"))
    assert not record.error and record.result["stats"]["area"] == 100
    app.db.save(
        key,
        {"user": prompt, "answer": "先前结果"},
        expected=ChatPosition(0, 0, None),
        files=scaled_pair(1, "0.99999999999999999"),
        output=record.result | {"notices": record.notices, "losses": record.losses, "demo": False},
        command="rs.change",
    )
    return app, key


def test_K01_04_K01_05_K18_03_check_each_threshold_without_changing_existing_results(tmp_path):
    path = tmp_path / "旧比例.smartapp"
    app, key = previous(path)
    first = app.state(key)["current"]
    data = app.db.raster(key, 1, archive=True)
    assert hashlib.sha256(data).hexdigest() == first["rasterId"]
    renamed = run(app, key, "标题改成历史阈值")["current"]
    assert renamed["version"] == 2 and renamed["query"]["threshold"] == 1
    current = run(app, key, "阈值改成 2")["current"]
    assert current["version"] == 3 and current["stats"]["changed"] == 0
    assert run(app, key, "撤销")["current"] == renamed
    app = Service(Project(path))
    original = snapshot(app.db)
    expected = [{"version": version, **finding()} for version in (1, 2)]
    with patch.object(audit, "review_headers", wraps=audit.review_headers) as review:
        assert app.state(key)["current"] == renamed
        assert app.db.raster(key, 1, archive=True) == data
        assert not review.called
        assert check(app, key).result.get("rasterReview") == expected
        assert [c.kwargs["threshold"] for c in review.call_args_list] == [1, 2]
    assert snapshot(app.db) == original
    reply = run(app, key, "核对本次对话")["entries"][-1]
    assert reply["audit"]["rasterReview"] == expected and len(reply["problems"]) == 2
    for i, problem in enumerate(reply["problems"], 1):
        assert all(s in problem for s in (f"第 {i} 版", "第 1 层", "第 2 行", "第 2 列", "比例", "阈值"))
        assert ".tif" not in problem and "99999" not in problem
    assert run(app, key, "重做")["current"] == current
    assert app.db.raster(key, 1, archive=True) == data
    assert check(app, key).result["rasterReview"] == expected
