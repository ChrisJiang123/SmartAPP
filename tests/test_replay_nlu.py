import json

import pytest

from tools.replay_nlu import replay


def test_K07_03_replay_separates_unsupported_and_incorrect():
    rows = [
        (
            "比较两期影像，第 2 波段，阈值 12",
            {"goal": "raster", "behavior": "plan", "values": {"band": 2, "threshold": 12}},
        ),
        (
            "比较两期影像，第 2 波段，阈值 12",
            {"goal": "raster", "behavior": "plan", "values": {"band": 2, "threshold": 11}},
        ),
        ("未覆盖文本", {"goal": "vector", "behavior": "plan"}),
        ("不要计算 NDVI", {"behavior": "block"}),
        ("算 NDVI", {"behavior": "block"}),
        (
            "算 NDVI，红光第 1 层",
            {
                "goal": "raster_ndvi",
                "behavior": "ask",
                "values": {"red_band": 1, "nir_band": 2},
                "missing": ["nir_band"],
            },
        ),
    ]
    report = replay(
        json.dumps({"id": str(i), "ask": ask, "expect": expect, "followup": "计算NDVI，红光1，近红外2"})
        for i, (ask, expect) in enumerate(rows)
    )
    assert report["total"] == 6 and report["failedLines"] == [2, 5]
    assert report["counts"] == {
        "matched": 2,
        "wrong_value": 1,
        "rejected": 1,
        "missed_block": 1,
        "uncovered": 1,
    }
    assert not any(ask in str(report) for ask, _ in rows)


def test_K07_03_no_duplicate_case_credit():
    line = json.dumps({"id": "one", "ask": "请勿执行", "expect": {"behavior": "block"}})
    with pytest.raises(ValueError):
        replay([line, line])
    with pytest.raises(ValueError):
        replay([])
