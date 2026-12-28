"""A missing ground-truth value must not become an implicit calculation input."""

from collections import Counter

import pytest
from replay_flows import check_assumptions


def provenance(**kwargs):
    return {k: {"source": "default", "reason": "命令说明", "value": v} for k, v in kwargs.items()}


def test_K07_03_report_display_defaults_separately_from_operations():
    records = provenance(
        unit="m", side="all", title="缓冲区分析", shared_crs=False, export_uncovered=False
    )
    counts = Counter()
    assert check_assumptions({"goal": "vector", "values": {"radius": 15}}, records, counts)
    assert counts == {"titles": 1, "metric": 1, "noSideFilter": 1, "noExtraFile": 1, "separateCrs": 1}
    assert "缓冲区分析" not in str(counts)


@pytest.mark.parametrize(
    "key,value",
    [
        ("side", "east"),
        ("radius", 500),
        ("threshold", 20),
        ("band", 1),
        ("unit", "km"),
        ("unit", True),
        ("datum", "椭球高"),
        ("source", 4547),
        ("export_uncovered", True),
        ("shared_crs", 0),
    ],
)
def test_K07_03_detect_wrong_or_unjustified_assumptions(key, value):
    counts = Counter()
    assert not check_assumptions({"goal": "vector", "values": {}}, provenance(**{key: value}), counts)
    assert counts == {"unsupported": 1}


@pytest.mark.parametrize(
    "expected,label",
    [
        (
            {"goal": "vector", "values": {}, "extra_output": "uncovered.gpkg"},
            {"export_uncovered": False},
        ),
        ({"goal": "vector", "values": {}, "sources": ["shared"]}, {"shared_crs": False}),
        ({"goal": "vector", "values": {"side": "all"}}, {"side": "all"}),
        ({"goal": "raster", "values": {}}, {"side": "all"}),
    ],
)
def test_K07_03_reject_default_conflicting_with_fixture_or_wrong_task(expected, label):
    assert not check_assumptions(expected, provenance(**label), Counter())


@pytest.mark.parametrize(
    "record",
    [
        {"source": "unknown", "value": "m", "reason": "旧记录"},
        {"source": "inferred", "value": "m", "reason": "推断"},
        {"source": "default", "value": "m", "reason": "   "},
    ],
)
def test_K07_03_unverified_inference_needs_separate_reference(record):
    counts = Counter()
    assert not check_assumptions({"goal": "vector", "values": {}}, {"unit": record}, counts)
    assert counts["unsupported"] == 1
