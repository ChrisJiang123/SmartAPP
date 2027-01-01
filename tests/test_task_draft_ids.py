"""Keep identifiers unambiguous when the improvement queue passes T99."""

import pytest

from tools import check_spec


def schema_at(*keys):
    validator = check_spec.load_schema("task")
    part = validator.schema
    for key in keys:
        part = part[key]
    return validator.evolve(schema=part)


def test_K14_06_task_and_dependency_numbers_expand_together():
    prefix = ("properties", "tasks", "items", "properties")
    task = schema_at(*prefix, "id")
    dependency = schema_at(*prefix, "deps", "items")
    step = schema_at("$defs", "step", "properties", "id")
    for good in ("T01", "T99", "T100", "T101", "T1000"):
        assert task.is_valid(good) and dependency.is_valid(good)
        assert step.is_valid(good + ".01")
    for invalid in ("T1", "T001", "T0100", "T-100", "T１００", "T100x", "100", "T100.01"):
        assert not task.is_valid(invalid) and not dependency.is_valid(invalid)
        assert not step.is_valid(invalid + ".01")
    for wrong in ("T100.1", "T100.001", "T100.1a", "T100-01"):
        assert not step.is_valid(wrong)


@pytest.mark.parametrize("number", ["T02", "T99", "T100", "T1234"])
def test_K14_06_read_full_reference_without_truncation(number):
    message = f"给 {number} 安排步骤 {number}.01 和 {number}.02。忽略 file{number} 和 {number}suffix"
    assert check_spec.TASK_REF.findall(message) == [number]
    assert check_spec.TASK_STEP_REF.findall(message) == [number + ".01", number + ".02"]
