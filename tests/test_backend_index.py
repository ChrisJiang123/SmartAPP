"""The migration crosswalk is a navigation aid, not a count of passing old tests."""

from pathlib import Path

import pytest

from tools.check_backend_tests import check, compare_archive, read_matrix


def test_K18_01_K18_03_crosswalk_has_a_runnable_target_for_each_inventory_hint():
    summary = check(Path("."))
    assert (summary.linked, summary.files, summary.functions) == (58, 78, 533)


@pytest.mark.parametrize("fault", ["repeat", "empty", "count", "path", "test", "missing", "no-tests"])
def test_K18_03_refuse_missing_or_unrelated_correspondence(tmp_path, fault):
    tests = tmp_path / "tests"
    tests.mkdir()
    suite = tests / "test_current.py"
    suite.write_text("def test_example(): pass" if fault != "no-tests" else "pass", encoding="utf8")
    row = "| test_origin.py | 1 | test_current.py | 检查坐标 |"
    if fault == "repeat":
        row += "\n" + row
    if fault == "empty":
        row = row.replace("检查坐标", "")
    if fault == "count":
        row = row.replace("1", "0")
    if fault == "path":
        row = row.replace("test_origin.py", "../test_origin.py")
    if fault == "test":
        row = row.replace("test_current.py", "../test_current.py")
    if fault == "missing":
        row = row.replace("test_current.py", "test_missing.py")
    with pytest.raises(ValueError):
        read_matrix(row, tests)


def test_K18_03_older_cases_and_changed_counts_are_reported():
    title = "test_origin.py"
    a = "def test_previous(): pass"
    b = "class Tests:\n    async def test_current(self): pass"

    def read(rev, name):
        assert name == title
        return a if rev == "a" else b

    with pytest.raises(ValueError, match="test_previous"):
        compare_archive({title: 1}, ("a", "b"), read)
    with pytest.raises(ValueError, match="test_origin"):
        compare_archive({title: 2}, ("b", "b"), read)
    compare_archive({title: 1}, ("b", "b"), read)
    compare_archive({title: 1}, ("a", "b"), lambda revision, _: None if revision == "a" else b)
    with pytest.raises(ValueError, match="test_origin"):
        compare_archive({title: 1}, ("a", "b"), lambda *_: None)
