"""Only compare completed trials of earlier versions using the same benchmark set."""

import hashlib
import json

import pytest
from test_installed_review import prepare
from test_trial_scores import summary

from tools.checkpoint import baseline, installed_page, preserve_review


def scenario(root):
    folder, previous, setup = prepare(root)
    summary(previous)
    saved = preserve_review(folder, previous).with_name("desktop.json")
    proof = {**previous, "installer": "SmartApp-0.0.100-win-x64.exe"}
    target = setup.with_name(proof["installer"])
    target.write_bytes(b"second installer")
    proof["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
    summary(proof)
    return folder, proof, saved


def test_K07_03_K18_03_only_keep_comparable_summary(tmp_path):
    folder, proof, previous = scenario(tmp_path)
    proof["baseline"] = baseline(previous, proof)
    page = preserve_review(folder, proof)
    assert "与 0.0.98 相比" in page.read_text("utf8")
    saved = json.loads(page.with_name("desktop.json").read_text("utf8"))
    assert set(saved["baseline"]) == {"installer", "sha256", "benchmark"}
    assert saved["baseline"] == proof["baseline"]
    assert "相同" in installed_page(page.parent, saved)
    assert len(saved["screenshots"]) == 12


@pytest.mark.parametrize(
    "reason",
    [
        "same",
        "future",
        "missing benchmark",
        "other set",
        "invalid package",
        "bad screenshot",
        "wrong version",
        "old shape",
        "unknown field",
    ],
)
def test_K07_03_do_not_compare_unrelated_records(tmp_path, reason):
    _, proof, path = scenario(tmp_path)
    data = json.loads(path.read_text("utf8"))
    if reason == "same":
        proof["installer"] = data["installer"]
    if reason == "future":
        proof["installer"] = "SmartApp-0.0.97-win-x64.exe"
    if reason == "missing benchmark":
        data.pop("benchmark")
    if reason == "other set":
        data["benchmark"]["casesSha256"] = "8" * 64
    if reason == "invalid package":
        (tmp_path / data["installer"]).write_bytes(b"changed")
    if reason == "bad screenshot":
        (path.parent / "buffer.png").write_bytes(b"old")
    if reason == "wrong version":
        data["installer"] = "../outside"
    if reason == "old shape":
        data["benchmark"]["quality"]["labeled"] = 400
    if reason == "unknown field":
        data["benchmark"]["rawText"] = "private"
    path.write_text(json.dumps(data), "utf8")
    with pytest.raises(ValueError):
        baseline(path, proof)


def test_K18_03_invalid_reference_does_not_enter_the_page(tmp_path):
    folder, proof, previous = scenario(tmp_path)
    proof["baseline"] = baseline(previous, proof)
    proof["baseline"]["installer"] = "<img onerror=alert(1)>"
    with pytest.raises(ValueError):
        installed_page(folder, proof)
