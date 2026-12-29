"""Compare historical tests as syntax only. No imports or fixture execution."""

import pytest

from tools.check_backend_tests import compare_archive, functions


def comparison(a, b):
    return compare_archive({"test_old.py": 1}, ("a", "b"), lambda rev, _: a if rev == "a" else b)


def test_K18_03_named_cases_keep_owner_and_skip_nested_helpers():
    assert functions("""
class A:
    def test_name(self):
        def test_inner(): pass
class B:
    async def test_name(self): pass
def test_name(): pass
""") == {"A.test_name", "B.test_name", "test_name"}


@pytest.mark.parametrize("prefix,indent", [("", ""), ("class Tests:\n", "    ")])
def test_K18_03_refuse_shadowed_test_in_one_scope(prefix, indent):
    with pytest.raises(ValueError, match="test_case"):
        functions(prefix + (indent + "def test_case(): pass\n") * 2)


def test_K18_03_signature_typing_comments_and_layout_do_not_mask_new_tests():
    source = "raise RuntimeError()\ndef test_x(i=1): assert i == 1"
    typed = "def test_x(i: int = 1) -> None:\n # comment\n assert i==1"
    diff = comparison(source, typed)
    assert diff.shared == 1 and not diff.added and not diff.changed
    new = comparison(None, typed)
    assert new.shared == 0 and new.added == ("test_old.py::test_x",) and not new.changed


@pytest.mark.parametrize(
    "change",
    [
        "def test_x(i=1): assert i == 2",
        "@check(1)\ndef test_x(i=1): assert i == 1",
        "def test_x(i=2): assert i == 1",
        "async def test_x(i=1): assert i == 1",
        "def test_x(i=1):\n helper()\n assert i == 1",
    ],
)
def test_K18_03_detect_case_changes_even_when_counts_match(change):
    diff = comparison("def test_x(i=1): assert i == 1", change)
    assert diff.shared == 1 and not diff.added and diff.changed == ("test_old.py::test_x",)


def test_K18_03_report_missing_case_after_owner_changes():
    with pytest.raises(ValueError, match="A.test_x"):
        comparison("class A:\n def test_x(self): pass", "class B:\n def test_x(self): pass")
