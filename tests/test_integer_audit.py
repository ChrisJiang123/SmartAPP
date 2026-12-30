"""An old title can share the same input while a later selection uses a different band."""

from unittest.mock import patch

from sa_agent.work import Service
from sa_tools import audit
from sa_tools.project import ChatPosition, Project
from sa_tools.registry import execute
from test_change import Q
from test_integer_raster import images
from test_lineage import run
from test_project_audit import check
from test_project_commit import snapshot
from test_raster_nodata import raster
from test_raster_replacement import PROMPT


def pair(delta):
    a = 2**56
    return [
        raster(dtype="uint64", name=name, values=(((a + x, v), (1, 2)), ((1, 2), (1, 2))))
        for name, x, v in (("前期原件.tif", 0, 5), ("后期原件.tif", delta, 11))
    ]


def prior(path, *, prompt=PROMPT):
    app = Service(Project(path))
    key = app.db.create()
    # Both 2**56 and 2**56 + 6 were read as 2**56 by the previous implementation.
    result = execute("rs.change", Q, pair(0))
    assert not result.error and result.result["stats"]["area"] == 0
    app.db.save(
        key,
        {"user": prompt, "answer": "早期项目"},
        expected=ChatPosition(0, 0, None),
        files=pair(6),
        output=result.result | {"notices": result.notices, "losses": result.losses, "demo": False},
        command="rs.change",
    )
    return app, key


def test_K01_04_K01_05_K18_03_recheck_same_batch_by_actual_layer_and_only_on_request(tmp_path):
    app, key = prior(tmp_path / "历史项目.smartapp")
    assert run(app, key, "标题改成历史整数")["current"]["version"] == 2
    control = run(app, key, "比较两期影像，第 2 波段，阈值 5")["current"]
    assert control["version"] == 3 and control["stats"]["area"] == 100
    before = snapshot(app.db)
    with patch.object(audit, "review_headers", wraps=audit.review_headers) as read:
        for i in (0, 1):
            app.state(key)
            app.db.raster(key, 1, archive=True)
            assert read.call_count == i * 2
            result = check(app, key)
            assert not result.error and result.result["batches"] == 1
            assert result.result.get("rasterReview") == [
                {"version": n, "source": "after", "reason": "integer", "band": 1} for n in (1, 2)
            ]
            assert read.call_count == (i + 1) * 2
    assert snapshot(app.db) == before


def test_K01_04_K01_05_K18_03_explain_old_integer_loss_and_preserve_new_result(tmp_path):
    path = tmp_path / "核查.smartapp"
    app, key = prior(path)
    old = app.state(key)["current"]
    data = app.db.raster(key, 1, archive=True)
    current = run(app, key, PROMPT, list(images(2**53, 6, "uint64")))["current"]
    assert current["version"] == 2 and current["stats"]["area"] == 100
    reopened = Service(Project(path))
    reviewed = run(reopened, key, "核对本次对话")
    assert reviewed["current"] == current
    notice = reviewed["entries"][-1]
    assert "摘要一致" in notice["answer"] and "复核" in notice["answer"]
    assert len(notice["problems"]) == 1
    detail = notice["problems"][0]
    for word in ("第 1 版", "后期影像", "第 1 层", "整数", "精度"):
        assert word in detail
    assert "原件.tif" not in str(notice) and str(2**56) not in str(notice)
    assert app.db.raster(key, 1, archive=True) == data
    assert run(reopened, key, "撤销")["current"] == old
    assert run(reopened, key, "核对本次对话")["entries"][-1]["problems"] == [detail]
    assert run(reopened, key, "重做")["current"] == current
