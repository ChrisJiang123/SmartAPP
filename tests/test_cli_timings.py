"""A faster invocation is comparable only if it did the same work."""

import copy

import pytest
from time_cli import cases, measure, verify


def test_K03_06_measure_rejects_mismatched_work():
    names = {"list", "describe", "help", "batch", "invalid", "sample"}
    assert cases().keys() == names
    report = measure(1)
    assert report.keys() == names
    assert report["invalid"]["status"] == 1
    assert all(report[k]["status"] == 0 for k in names - {"invalid"})
    assert all(len(row["output"]) == 64 and row["medianMs"] > 0 for row in report.values())
    copy_report = copy.deepcopy(report)
    copy_report["batch"]["medianMs"] += 1
    verify(report, copy_report)
    for field in ["command", "status", "output", "repeat"]:
        changed = copy.deepcopy(copy_report)
        changed["sample"][field] = None
        with pytest.raises(ValueError, match="sample"):
            verify(report, changed)
    del copy_report["invalid"]
    with pytest.raises(ValueError):
        verify(report, copy_report)
    with pytest.raises(ValueError):
        measure(0)
