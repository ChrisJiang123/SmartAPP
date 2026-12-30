"""An old change can be wrong even when both integer inputs were read exactly."""

import hashlib
from unittest.mock import patch

import pytest
from sa_agent.work import Service
from sa_data.pair_review import HistoricalDifference
from sa_tools import audit
from sa_tools.project import ChatPosition, Project
from sa_tools.registry import execute
from test_difference_positions import SAY
from test_integer_difference import QUERY
from test_lineage import run
from test_prior_differences import warning
from test_project_audit import check
from test_project_commit import snapshot
from test_raster_nodata import raster


def previous(path, *, prompt=SAY):
    app = Service(Project(path))
    key = app.db.create()

    # A calibration of 2**-56 multiplies a rounded difference of 2**56 to 1.
    # The true difference at the upper left is 2**56 - 1.
    def inputs(initial):
        from decimal import Decimal

        scale = format(Decimal.from_float(2**-56), "f")
        tag = f'<GDALMetadata><Item name="SCALE" role="scale" sample="0">{scale}</Item></GDALMetadata>'
        return [
            raster(
                dtype="uint64",
                name=name,
                values=(((v, u), (0, 3)), ((18, 3), (1, 3))),
                extra=((42112, "s", 0, tag, False),),
            )
            for name, v, u in (("前期.tif", initial, 7), ("后期.tif", 2**56, 5))
        ]

    original = execute("rs.change", QUERY, inputs(0))
    assert not original.error and original.result["stats"]["area"] == 100
    app.db.save(
        key,
        {"user": prompt, "answer": "早期项目"},
        expected=ChatPosition(0, 0, None),
        files=inputs(1),
        output=original.result | {"notices": original.notices, "losses": original.losses, "demo": False},
        command="rs.change",
    )
    return app, key


@pytest.mark.parametrize("stage", ["allocate", "compare"])
def test_K01_04_K18_03_K01_05_never_report_a_completed_comparison_on_memory_failure(tmp_path, stage):
    app, key = previous(tmp_path / "复核资源.smartapp")
    where = "__init__" if stage == "allocate" else "add"
    with patch.object(HistoricalDifference, where, side_effect=MemoryError):
        reply = run(app, key, "核对本次对话")["entries"][-1]
        assert reply["audit"]["rasterReview"] == [{"version": 1, "source": "pair", "reason": "memory"}]
        assert len(reply["problems"]) == 1 and "内存" in reply["problems"][0]
        assert "第 1 行" not in reply["problems"][0]
    assert check(app, key).result["rasterReview"] == [{"version": 1, **warning()}]


def test_K01_04_K18_03_K01_05_review_versions_by_band_not_current_title_or_head(tmp_path):
    path = tmp_path / "旧版相减.smartapp"
    app, key = previous(path)
    assert run(app, key, "标题改成旧图")["current"]["version"] == 2
    current = run(app, key, "比较两期影像，第 2 波段，阈值 1")["current"]
    assert current["version"] == 3 and current["stats"]["area"] == 100
    data = app.db.raster(key, 3, archive=True)
    assert hashlib.sha256(data).hexdigest() == current["rasterId"]
    assert run(app, key, "撤销")["current"]["version"] == 2
    app = Service(Project(path))
    expected = [{"version": n, **warning()} for n in (1, 2)]
    db_before = snapshot(app.db)
    with patch.object(audit, "review_headers", wraps=audit.review_headers) as scan:
        assert check(app, key).result["rasterReview"] == expected
        assert scan.call_count == 2
    assert snapshot(app.db) == db_before
    say = run(app, key, "核对本次对话")["entries"][-1]
    assert say["audit"]["rasterReview"] == expected and len(say["problems"]) == 2
    for n, problem in enumerate(say["problems"], 1):
        assert all(s in problem for s in (f"第 {n} 版", "第 1 层", "第 1 行", "第 1 列", "差值"))
        assert ".tif" not in problem and str(2**56) not in problem
    assert run(app, key, "重做")["current"] == current
    assert app.db.raster(key, 3, archive=True) == data
    assert check(app, key).result["rasterReview"] == expected


def test_K01_05_K18_03_memory_failure_while_reading_is_attributed_to_the_period(tmp_path):
    app, key = previous(tmp_path / "读取资源.smartapp")
    with patch("sa_tools.raster_sources.samples", side_effect=MemoryError):
        report = run(app, key, "核对本次对话")["entries"][-1]
    assert report["audit"]["rasterReview"] == [
        {"version": 1, "source": role, "reason": "memory_read"} for role in ("before", "after")
    ]
    for period, detail in zip(("前期", "后期"), report["problems"], strict=True):
        assert period in detail and "内存" in detail and "读完" in detail
