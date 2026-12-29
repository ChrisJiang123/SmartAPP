"""Archived text examples may supply data, never test helpers or executable code."""

import hashlib

import pytest

from tools.replay_parameters import Case, PromptTable, compare


def table(source):
    raw = source.encode()
    return PromptTable(raw, hashlib.sha256(raw).hexdigest())


def test_K18_03_collect_only_literal_text_and_expected_parameters():
    data = table("""
GOAL='比较两期'
ENDINGS=('。','，按地块统计')
@pytest.mark.parametrize("ending",ENDINGS)
@pytest.mark.parametrize("text,band,limit",[(GOAL+'，阈值3，第2波段',2,3.0)])
def test_pair(text,band,limit,ending):
    raise AssertionError("never executed")
""")
    assert data.cases("test_pair", "ending") == ("。", "，按地块统计")
    assert data.cases("test_pair", "text,band,limit") == (("比较两期，阈值3，第2波段", 2, 3.0),)
    with pytest.raises(ValueError):
        data.cases("test_pair", "gone")


def test_K18_03_tampered_or_computed_cases_are_not_read():
    with pytest.raises(ValueError):
        PromptTable(b"pass", "0" * 64)
    data = table("""
@pytest.mark.parametrize('words',[str(10)])
def test_sample(words):
    pass
""")
    with pytest.raises(ValueError):
        data.cases("test_sample", "words")


def test_K18_02_K18_03_distinguish_value_match_clarification_and_mismatch():
    rows = [
        Case("a", "学校周边半公里缓冲，按亩输出", "buffer", {"radius": 500, "area_unit": "亩"}),
        Case("a", "学校周边一公里和两公里做缓冲区，统计覆盖面积。"),
        Case("b", "比较两期影像，第1波段，阈值0.2.3"),
        Case("c", "比较两期影像，第3波段，阈值1", "change", {"band": 2, "threshold": 1}),
        Case("d", "比较两期影像，第2波段，阈值1"),
    ]
    result = compare(rows)
    assert (result.matched, result.refused, result.questions) == (1, 1, 1)
    assert result.differences == ["c", "d"]
