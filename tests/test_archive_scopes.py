"""Check unsupported requirements as well as the result of extracting valid numbers."""

import hashlib

import pytest

from tools.replay_parameters import Case, PromptTable, compare


def test_K18_03_K07_03_match_diagnostic_instead_of_arbitrary_rejection():
    text = "比较两期影像，第 2 波段，阈值 4，只统计下降的像元"
    summary = compare(
        [
            Case("correct", text, explain=("下降", "绝对差")),
            Case("wrong_term", text, explain=("增加值", "绝对差")),
            Case("wrong_reason", text, explain=("下降", "按方向")),
            Case("unrelated", "没有这个请求", explain=("下降", "绝对差")),
            Case("incomplete", "学校周边100米缓冲，源EPSG:4547", explain=("下降", "绝对差")),
        ]
    )
    assert (summary.matched, summary.refused, summary.questions) == (0, 1, 0)
    assert summary.differences == ["wrong_term", "wrong_reason", "unrelated", "incomplete"]


def read(expression):
    raw = ("TEXT='地块源４５４７'" + chr(10) + "X=" + expression).encode()
    return PromptTable(raw, hashlib.sha256(raw).hexdigest()).constant("X")


def test_K18_03_allow_literal_zonal_substitution():
    assert read("TEXT.replace('４５４７','4326')") == "地块源4326"


@pytest.mark.parametrize(
    "expression",
    [
        "TEXT.upper()",
        "TEXT.replace('４５４７',str(4326))",
        "TEXT.replace('４５４７','4326',1)",
        "TEXT.replace('４５４７','4326',extra=True)",
        "TEXT.replace('','4326')",
        "TEXT.replace('missing','4326')",
        "TEXT.replace(TEXT,'4326')",
        "TEXT.replace('４５４７','4326').replace('4326','4490')",
    ],
)
def test_K18_03_no_arbitrary_method_calls(expression):
    with pytest.raises(ValueError):
        read(expression)
