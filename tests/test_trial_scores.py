"""Display only verified counts for the same installer on the offline review."""

import json

import pytest
from installed_benchmark import CASES
from test_installed_review import prepare

from tools.checkpoint import installed_page, preserve_review


def summary(proof):
    proof["benchmark"] = {
        "casesSha256": CASES,
        "installerSha256": proof["sha256"],
        "total": 150,
        "completed": 120,
        "blocked": 30,
        "failedLines": [],
        "passed": True,
        "quality": {
            "labeled": 334,
            "matched": 334,
            "quotes": 26,
            "classified": 638,
            "unexpected": 0,
            "passed": True,
        },
    }
    return proof["benchmark"]


def test_K07_03_K18_03_page_separates_intentional_blocks_and_parameters(tmp_path):
    folder, proof, _ = prepare(tmp_path)
    assert "本次未运行安装版对话评测" in installed_page(folder, proof)
    result = summary(proof)
    page = preserve_review(folder, proof)
    content = page.read_text("utf8")
    assert "共 150 组" in content and "完成 120 组" in content and "按预期拦截 30 组" in content
    assert "334 / 334" in content and "638" in content and "未说明来源 0 项" in content
    saved = json.loads((page.parent / "desktop.json").read_text("utf8"))
    assert saved["benchmark"] == result and installed_page(page.parent, saved) == content


@pytest.mark.parametrize(
    "key,value",
    [
        ("installerSha256", "b" * 64),
        ("casesSha256", "invalid"),
        ("total", 1),
        ("completed", ""),
        ("blocked", True),
        ("completed", 121),
        ("failedLines", [1]),
        ("private", "do not include"),
        ("passed", 1),
        ("quality", None),
    ],
)
def test_K18_03_reject_unrelated_invalid_or_failed_benchmark(tmp_path, key, value):
    folder, proof, _ = prepare(tmp_path)
    report = summary(proof)
    report[key] = value
    with pytest.raises(ValueError):
        preserve_review(folder, proof)


@pytest.mark.parametrize(
    "key,value",
    [
        ("passed", False),
        ("matched", 335),
        ("labeled", 0),
        ("unexpected", -1),
        ("unexpected", True),
        ("unexpected", 5),
        ("classified", 310),
        ("quotedText", "private"),
    ],
)
def test_K07_03_do_not_publish_inconsistent_parameter_scores(tmp_path, key, value):
    folder, proof, _ = prepare(tmp_path)
    report = summary(proof)
    report["quality"][key] = value
    with pytest.raises(ValueError):
        installed_page(folder, proof)
