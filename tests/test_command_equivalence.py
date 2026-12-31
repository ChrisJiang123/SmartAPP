"""Compare registry responses to three independent expressions of each user request."""

import json
from copy import deepcopy

import pytest
from sa_agent import work
from sa_tools.project import Project
from sa_tools.registry import execute
from test_archive import sample_zip
from test_command_phrases import HISTORY, UTTERANCES
from test_gis import files
from test_lineage import run
from test_summary_dialogue import PACK, PLAIN

INPUTS = {
    **UTTERANCES,
    "data.unpack": (lambda: [sample_zip()], PACK),
    "data.summary": (files, PLAIN),
}


def capture(monkeypatch):
    output = []

    def record(route, params, *args, **kwargs):
        arguments = deepcopy(params)
        reply = execute(route, params, *args, **kwargs)
        # The service can add origins and stamps after the registry returns.
        output.append((route, arguments, reply.model_dump(mode="json")))
        return reply

    monkeypatch.setattr(work, "execute", record)
    return output


def compare(replies):
    baseline = replies[0]
    assert len(replies) == 3
    for route, params, response in replies:
        assert not response["error"] and not response["choice"]
        assert response["outcome"] in {"changed", "unchanged"}
        # Compare every field, including binary exports. Keep raw files out of pytest diffs.
        assert route == baseline[0] and params == baseline[1]
        assert response.keys() == baseline[2].keys()
        for key, value in response.items():
            same = json.dumps(value, sort_keys=True, allow_nan=False) == json.dumps(
                baseline[2][key], sort_keys=True, allow_nan=False
            )
            assert same, (route, key)


@pytest.mark.parametrize("name", INPUTS)
def test_K18_02_K18_03_three_prompts_same_input_same_command_reply(tmp_path, monkeypatch, name):
    svc = work.Service(Project(tmp_path / "说法.smartapp"))
    make, words = INPUTS[name]
    inputs = make()
    replies = capture(monkeypatch)
    answers = []
    expected = [name, "data.summary"] if name == "data.unpack" else [name]
    assert len(set(words)) == 3
    for phrase in words:
        start = len(replies)
        entry = run(svc, svc.db.create(), phrase, inputs)["entries"][-1]
        assert entry["user"] == phrase and entry["answer"]
        assert [route for route, _, _ in replies[start:]] == expected
        answers.append(entry["answer"])
    for index in range(len(expected)):
        compare(replies[index :: len(expected)])
    assert len(set(answers)) == 1


@pytest.mark.parametrize("name", HISTORY)
def test_K18_02_K18_03_same_result_by_current_or_explicit_version(tmp_path, monkeypatch, name):
    svc = work.Service(Project(tmp_path / "历史.smartapp"))
    key = svc.db.create()
    prerequisite, words = HISTORY[name]
    make, prior = UTTERANCES[prerequisite]
    current = run(svc, key, prior[0], make())["current"]
    assert current["version"] == 1
    replies = capture(monkeypatch)
    answers = []
    for phrase in words:
        state = run(svc, key, phrase)
        assert state["current"] == current and state["entries"][-1]["user"] == phrase
        answers.append(state["entries"][-1]["answer"])
    assert len(set(answers)) == 1
    # These forms differ only in whether the current version was named.
    assert [item[1].get("version") for item in replies] == (
        [None] * 3 if name == "project.audit" else [None, 1, None]
    )
    normalized = []
    for route, params, reply in replies:
        assert route == name
        # A parcel request always names the same exact identifier, even when
        # the optional version is omitted. No other arguments may change.
        arguments = {key: value for key, value in params.items() if key != "version"}
        assert arguments == ({"parcel_id": "0"} if name == "project.parcels" else {})
        if name.endswith("archive"):
            assert reply["result"]["version"] == 1
        normalized.append((route, arguments, reply))
    compare(normalized)
