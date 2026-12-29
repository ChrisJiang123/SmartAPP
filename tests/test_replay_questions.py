"""Replaying a question requires more than the right numbers on the last turn."""

from copy import deepcopy

import pytest
from replay_questions import Question, matched


def test_K18_03_K07_03_rejected_prompts_have_no_ready_plan():
    case = Question("test", "survey", "冲突")
    row = {"user": "冲突", "answer": "请核实资料。"}
    first = {"entries": [row], "current": None}
    assert matched(case, first, None)
    for key, value in [
        ("options", ["替代"]),
        ("retry", ["冲突"]),
        ("basisQuestions", [{"missing": ["epsg"]}]),
        ("answer", ""),
    ]:
        assert not matched(case, first | {"entries": [row | {key: value}]}, None)
    assert not matched(case, first | {"current": {"version": 1}}, None)


@pytest.mark.parametrize(
    "fault", ["answer", "early", "turn", "quote", "version", "value", "missing", "options"]
)
def test_K18_03_K07_03_check_both_turns_and_evidence(fault):
    case = Question(
        "test", "survey", "检查点误差，投影待核实", "EPSG:4547", {"epsg": 4547}, ("epsg",), {"epsg": 2}
    )
    row = {"user": case.text, "answer": "请核实编号。", "basisQuestions": [{"missing": ["epsg"]}]}
    first = {"entries": [row], "pending": 1, "current": None}
    result = {
        "query": {"epsg": 4547},
        "version": 1,
        "origins": {"epsg": {"source": "user", "turn": 2, "quote": case.reply, "value": 4547}},
    }
    last = {"entries": [deepcopy(row), {"user": case.reply, "answer": "已计算。"}], "current": result}
    assert matched(case, first, last)
    if fault == "answer":
        last["entries"][-1]["answer"] = ""
    if fault == "early":
        first["current"] = result
    if fault == "turn":
        result["origins"]["epsg"]["turn"] = 1
    if fault == "quote":
        result["origins"]["epsg"]["quote"] = "另一句"
    if fault == "version":
        result["version"] = 2
    if fault == "value":
        result["query"]["epsg"] = 4548
    if fault == "missing":
        row["basisQuestions"][0]["missing"] = ["datum"]
    if fault == "options":
        row["options"] = ["预选"]
    assert not matched(case, first, last)
