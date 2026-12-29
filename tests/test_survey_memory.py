"""The working set, not the old form limit, controls paired-table capacity."""

import pytest
from sa_data import memory
from sa_tools.registry import execute
from test_survey import Q, sample
from test_survey_extents import capacity


def test_K18_03_K01_03_process_past_legacy_limit():
    file = capacity(10001, swap_at=None)
    checked = execute("data.check", {}, [file])
    assert not checked.error and not checked.result["issues"]
    info = checked.result["layers"][0]
    assert info["controls"] == 5001 and info["checks"] == 5000 and info["count"] == 10001
    result = execute("survey.fit", Q, [file])
    assert not result.error and result.result["stats"]["controls"] == 5001
    assert result.result["stats"]["checks"] == 5000
    reversed_row = execute("survey.fit", Q, [capacity(10001)])
    assert reversed_row.error == "survey_extent" and "9999" in reversed_row.notices[0]
    invalid = execute("survey.fit", Q, [capacity(10001, swap_at=10000)])
    assert invalid.error == "survey_extent" and "10000" in invalid.notices[0]


@pytest.mark.parametrize("available", [0, None])
def test_K18_03_K01_03_skip_fit_without_memory(monkeypatch, available):
    def free():
        if available is None:
            raise OSError
        return available

    monkeypatch.setattr(memory, "available", free)
    reply = execute("survey.fit", Q, [sample()])
    assert reply.error == "survey_memory" and not reply.result
