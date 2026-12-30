"""Scope of the archive checkpoint comparison and the sole unresolved unit case."""

import re

import pytest
import replay_checkpoint_history as replay

from tools.replay_migration import ROOT, evidence, jobs


@pytest.mark.parametrize("path", list(replay.DIGESTS))
def test_K18_03_checkpoint_inputs_must_be_pinned(path):
    with pytest.raises(ValueError, match=path):
        replay.source(path, b"unverified")


def test_K18_02_K18_03_check_all_polite_and_repeat_forms():
    variants = list(replay.phrases())
    assert len(variants) == len(set(variants)) == 5 * 2 * 2 * 2 * 24 * 5
    assert "不对，帮我再撤回上一步的修改！" in variants
    assert "再撤销" in variants and "恢复到上一版" in variants
    with pytest.raises(AssertionError):
        replay.compare_undo(re.compile("撤销"))


def test_K18_03_checkpoints_have_an_archive_check_and_review_item():
    data = (ROOT / "docs/migration/evidence.md").read_text("utf8")
    jobs_status = {key: 0 for key in jobs(ROOT)}
    path = "tests/replay_checkpoint_history.py"
    assert path in jobs_status
    jobs_status[path] = 1
    result = evidence(data, jobs_status)
    (checkpoint,) = [row for row in result if row["original"] == "core/sg_agent/checkpoints.py"]
    assert checkpoint["checks"] == ["inventory", "dialogues", path]
    assert checkpoint["questions"] == [5] and not checkpoint["checksPassed"]


def test_K18_03_current_only_rows_require_a_distinct_label():
    data = (ROOT / "docs/migration/evidence.md").read_text("utf8")
    old = next(s for s in data.splitlines() if s.startswith("| core/sg_agent/checkpoints.py "))
    current = "| core/sg_agent/checkpoints.py | 当前检查 | inventory | — | 仅执行当前测试。 |"
    audit = {key: 0 for key in jobs(ROOT)}
    rows = evidence(data.replace(old, current), audit)
    (row,) = [r for r in rows if r["original"] == "core/sg_agent/checkpoints.py"]
    assert row["checks"] == ["inventory", "dialogues"] and row["method"] == "当前检查"
    with pytest.raises(ValueError):
        evidence(data.replace(old, current.replace("当前检查", "原测试")), audit)
