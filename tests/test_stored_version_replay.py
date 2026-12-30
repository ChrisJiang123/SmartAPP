"""A subset of migrated faults must never count as the whole prior run store."""

import pytest
import replay_stored_versions as history


def test_K18_03_check_fixture_before_extracting_parameters():
    with pytest.raises(ValueError, match="摘要"):
        history.generate(b"def test_custom(): pass")


def test_K01_05_K18_03_every_original_fault_has_a_scope():
    names = history.RELATED + history.OUTSIDE
    assert len(set(names)) == len(names) == 32
    assert {"result-only", "archive-only", "missing", "content", "duplicate-key"} <= set(history.RELATED)
    assert {"agent", "manifest", "plan_id"} <= set(history.OUTSIDE)
    assert set(history.COMMIT) == {"archive", "result", "title", "skip"}
    assert set(history.mapping(names)) == set(history.RELATED)
    for changed in [names[1:], (*names, "unseen"), (*names, names[0])]:
        with pytest.raises(ValueError):
            history.mapping(changed)
