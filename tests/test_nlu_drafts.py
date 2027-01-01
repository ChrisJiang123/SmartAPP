"""Anonymous summaries yield task drafts without touching the active list."""

import json
from copy import deepcopy

import pytest

from tools.check_spec import BACKLOG, load_schema, load_yaml
from tools.nlu_drafts import drafts
from tools.replay_nlu import replay


def cases():
    def line(index, ask, expected):
        return json.dumps({"id": "编号保密" + str(index), "ask": ask, "expect": expected})

    return [
        line(
            1,
            "比较两期影像，第 2 波段，阈值 12",
            {"goal": "raster", "behavior": "plan", "values": {"band": 2, "threshold": 11}},
        ),
        line(2, "算 NDVI", {"behavior": "block"}),
        line(3, "未覆盖文本", {"goal": "保密专业", "behavior": "plan"}),
        line(4, "不要计算 NDVI", {"behavior": "block"}),
        line(
            5,
            "比较两期影像，第 3 波段，阈值 12",
            {"goal": "raster", "behavior": "plan", "values": {"band": 3, "threshold": 13}},
        ),
    ]


def test_K14_05_K14_06_anonymous_groups_and_new_ids():
    report = replay(cases())
    before = deepcopy(report)
    work = drafts(report["counts"], ["T100", "T02", "T99"])
    assert report == before and report["failedLines"] == [1, 2, 5]
    assert [item["id"] for item in work] == ["T101", "T102"]
    assert "拒绝" in work[0]["title"] and "1 条" in work[0]["note"]
    assert "参数" in work[1]["title"] and "2 条" in work[1]["note"]
    assert all(
        item["status"] == "todo" and item["steps"][0]["id"] == item["id"] + ".01" for item in work
    )
    assert work == drafts(dict(reversed(report["counts"].items())), ["T99", "T100"])
    text = json.dumps(work, ensure_ascii=False)
    for token in (
        "编号保密",
        "比较两期影像",
        "保密专业",
        "算 NDVI",
        "threshold",
        "未覆盖文本",
        "failedLines",
    ):
        assert token not in text


def test_K14_06_each_observed_failure_has_one_valid_draft():
    backlog = load_yaml(BACKLOG)
    existing = [t["id"] for t in backlog["tasks"]]
    outcomes = [
        "missed_block",
        "wrong_action",
        "wrong_missing",
        "wrong_value",
        "wrong_output",
        "wrong_source",
        "wrong_format",
        "extra_value",
        "rejected_valid",
    ]
    work = drafts(dict.fromkeys(outcomes, 1), existing)
    assert len(work) == len(outcomes) == len({item["title"] for item in work})
    assert not set(existing) & {item["id"] for item in work}
    load_schema("task").validate({**backlog, "tasks": backlog["tasks"] + work})
    assert drafts({"uncovered": 3, "matched": 4, "rejected": 1}, existing) == []


@pytest.mark.parametrize(
    "counts,ids",
    [
        ({"secret-new-status": 1}, ["T04"]),
        ({"wrong_action": False}, ["T04"]),
        ({"missed_block": -1}, ["T04"]),
        ({"wrong_value": 1}, ["T04", "T04"]),
        ({"wrong_format": 2}, ["T010"]),
        ({"wrong_format": 2}, ["T1"]),
    ],
)
def test_K14_06_do_not_guess_when_summary_or_identifiers_invalid(counts, ids):
    with pytest.raises(ValueError):
        drafts(counts, ids)
