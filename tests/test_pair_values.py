"""Whole-scene and parcel requests use exactly the numbers that were typed."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import DetailedIssue, Issue
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_ndvi import scene

GOAL = "比较两期遥感影像，"
PARCEL = "，按地块统计变化面积，地块源 EPSG:4547。"
INVALID = [
    "第1.5波段",
    "第1，5波段",
    "第1点5波段",
    "第1+5波段",
    "第1或第2波段",
    "第1波段或者第2",
    "B04",
    "阈值20℃",
    "阈值20±3",
    "第１．５波段",
    "波段2.7",
    "第 1 2 波段",
    "第1波段2",
    "第2波段和3",
    "第2波段，波段未知",
    "波段1A",
    "B04波段",
    "单波段影像，第2波段",
    "第0波段",
    "阈值20波段",
    "阈值20.0.1",
    "阈值为0.5.5",
    "阈值 2 0",
    "阈值 1. 5",
    "阈值 1 .5",
    "阈值 20，30",
    "阈值 20，阈值未知",
    "阈值20dB",
    "阈值20点5",
    "阈值20万",
    "阈值20/2",
    "阈值 0.0000001",
    "阈值 10000000001",
]
SPLICES = ["阈值2第1波段0", "阈值1波段2.5", "阈值0第1层.5", "阈值20第1层20", "阈值4第1波段.25"]
VALID = [
    ("阈值 0.25，第 1 波段", 1, 0.25),
    ("阈值 20，1 波段", 1, 20),
    ("第 1 波段绝对差值阈值 20", 1, 20),
    ("多波段影像，波段３，阈值为１．２５", 3, 1.25),
    ("单波段影像，第1波段，阈值设置为0.000001", 1, 0.000001),
    ("第32波段，阈值:10000000000", 32, 1e10),
]


@pytest.mark.parametrize("ending", ["，统计变化面积。", PARCEL])
@pytest.mark.parametrize("fields", INVALID + SPLICES)
def test_K18_03_K07_03_never_strip_a_band_from_inside_a_threshold(fields, ending):
    for prior in [None, {"band": 1, "threshold": 20}]:
        with pytest.raises(Issue):
            parse(GOAL + fields + ending, prior)


@pytest.mark.parametrize("ending", ["。", PARCEL])
@pytest.mark.parametrize("fields,band,limit", VALID)
def test_K18_03_K07_03_exact_numeric_fields_and_limits(fields, band, limit, ending):
    data = {"band": band, "threshold": limit}
    if ending == PARCEL:
        data["source"] = 4547
    for prior in [None, {"band": 2, "threshold": 15}]:
        plan = parse(GOAL + fields + ending, prior)
        assert plan.action == "change" and plan.query == data


@pytest.mark.parametrize("ending", ["。", PARCEL])
def test_K18_03_combined_field_error_names_both(ending):
    with pytest.raises(DetailedIssue) as problem:
        parse(GOAL + "第1.5波段，阈值20.0.1" + ending, None, True)
    assert "波段" in problem.value.notice and "阈值" in problem.value.notice


@pytest.mark.parametrize("value", ["0", "0.0000001", "10000000001", "9" * 400])
def test_K18_03_threshold_is_validated_before_asking_about_parcels(value):
    for text, prior in [
        (GOAL + "第1波段，阈值" + value + "，按地块统计变化面积", None),
        ("阈值改为" + value, {"band": 1, "threshold": 20}),
        ("阈值" + value, {"checkedBand": 1}),
    ]:
        with pytest.raises(DetailedIssue) as issue:
            parse(text, prior)
        assert "阈值" in issue.value.notice and "米" not in issue.value.notice


def test_K18_03_malformed_followup_does_not_replace_or_consume_pending_pair(tmp_path):
    svc = Service(Project(tmp_path / "对账.smartapp"))
    key = svc.db.create()
    initial = run(svc, key, "核对两期影像第1波段", pair())
    for words in ["阈值取0", "阈值改为10000000001", "阈值为1.5.5"]:
        state = run(svc, key, words)
        assert state["pending"] == initial["pending"] and state["current"] is None
        assert "阈值" in state["entries"][-1]["answer"]
    first = run(svc, key, "阈值为５")["current"]
    assert first["origins"]["threshold"]["quote"] == "阈值为５"
    for bad in SPLICES + ["第1.5波段，阈值20.0.1"]:
        broken = run(svc, key, GOAL + bad)
        assert broken["current"] == first and not broken["entries"][-1].get("options")
    second = run(svc, key, "阈值改成4")["current"]
    assert second["version"] == 2 and second["origins"]["band"] == first["origins"]["band"]


def test_K18_03_multi_band_preserves_original_spelling(tmp_path):
    svc = Service(Project(tmp_path / "原始输入.smartapp"))
    key = svc.db.create()
    result = run(
        svc, key, GOAL + "多波段影像，波段２，阈值为１．２５", [scene(), scene(red=[[3, 2], [1, 4]])]
    )["current"]
    assert result["origins"]["band"]["quote"] == "波段２"
    assert result["origins"]["threshold"]["quote"] == "阈值为１．２５"
    assert result["query"]["threshold"] == 1.25


@pytest.mark.parametrize(
    "words",
    [
        "地块源EPSG:45第1波段47，阈值5",
        "地块源EPSG:454第1层7，阈值5",
        "地块源EPSG:4547，阈值3，第1波段，单波段影像，多波段影像",
        "地块源EPSG:4547，阈值10000000000.00000001，第1波段",
        "地块源EPSG:4547，阈值0.000000999999999999999999，第1波段",
    ],
)
def test_K18_03_K02_02_adjacent_fields_and_decimal_bounds(words):
    with pytest.raises(Issue):
        parse(GOAL + words + "，按地块统计变化面积", None, True)
