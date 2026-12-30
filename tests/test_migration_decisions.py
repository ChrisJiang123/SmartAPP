"""The default checks may succeed even when a documented difference needs a decision."""

import json
import subprocess

import pytest

from tools import replay_migration as runner


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("failure", [False, True])
def test_K18_03_visible_questions_even_if_a_check_fails(tmp_path, monkeypatch, capsys, strict, failure):
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 4 if failure and len(calls) == 1 else 0)

    monkeypatch.setattr(runner.subprocess, "run", run)
    args = ["--archive", str(tmp_path)]
    status = runner.main(args + (["--require-no-pending"] if strict else []))
    result = json.loads(capsys.readouterr().out)
    assert len(calls) == len(runner.jobs(tmp_path))
    assert status == int(strict or failure)
    assert result["passed"] == (not (strict or failure))
    assert result["checksPassed"] == (not failure)
    assert result["noPendingRequired"] == strict
    questions = result["pendingReviews"]
    assert [row["question"] for row in questions] == [5, 6, 7, 8]
    assert questions[3]["sources"] == ["smartgis/projected_crs.py"]
    for item in questions:
        assert item["document"] == "docs/questions.md"
        assert item["sources"] == sorted(
            row["original"] for row in result["evidence"] if item["question"] in row["questions"]
        )
    assert result["contactReview"]["question"] == 7
    assert all("--require-contact-parity" not in call for call in calls)


def test_K18_03_unavailable_table_is_not_an_empty_review_queue(tmp_path, monkeypatch, capsys):
    def missing(*args):
        raise ValueError("missing")

    monkeypatch.setattr(runner, "evidence", missing)
    monkeypatch.setattr(
        runner.subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(argv, 0)
    )
    assert runner.main(["--archive", str(tmp_path)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["pendingReviews"] is None and not report["checksPassed"]


def test_K18_03_review_list_comes_from_the_document():
    assert runner.pending_reviews([{"original": "x", "questions": []}]) == []
    assert runner.pending_reviews(
        [{"original": "z", "questions": [7]}, {"original": "a", "questions": [7]}]
    ) == [{"document": "docs/questions.md", "question": 7, "sources": ["a", "z"]}]
