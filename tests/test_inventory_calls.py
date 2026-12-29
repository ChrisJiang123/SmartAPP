"""A migration claim needs both the documented command and module in one passing test."""

from types import SimpleNamespace

import pytest

from tools.check_inventory_calls import Observation, Route, routes


def test_K18_02_K18_03_one_case_must_cover_both_parts():
    claim = Route("pair_grid.py", "core/sa_data/change.py", "rs.check_pair", "tests/test_pair_grid.py")
    seen = Observation([claim])
    correct = {claim.module}
    wrong = {"core/sa_data/pair_check.py"}
    for test, modules, commands in (
        (claim.test, correct, {"rs.change"}),
        (claim.test, wrong, {claim.command}),
        ("tests/test_other.py", correct, {claim.command}),
    ):
        seen.record(test, modules, commands)
    assert seen.missing() == [claim]
    seen.record(claim.test, correct, {claim.command})
    assert seen.missing() == []


@pytest.mark.parametrize("outcome,when", [("skipped", "call"), ("failed", "call"), ("passed", "setup")])
def test_K18_03_incomplete_tests_give_no_evidence(outcome, when):
    claim = Route("distance.py", "core/sa_spec/distance.py", "gis.buffer", "tests/test_distance.py")
    seen = Observation([claim])
    report = SimpleNamespace(nodeid=claim.test + "::test_radius", when=when, passed=outcome == "passed")
    seen.modules.add(claim.module)
    seen.commands.add(claim.command)
    seen.pytest_runtest_logreport(report)
    assert seen.missing() == [claim]


def test_K18_02_check_document_paths_before_starting_pytest():
    items = routes()
    assert len(items) == len({row.original for row in items}) == 47
    for row in items:
        assert row.test.startswith("tests/test_") and row.test.endswith(".py")
        assert row.module.startswith(("tests/", "core/"))
