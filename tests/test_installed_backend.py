"""The main window and its local service must exit on each installed run."""

import pytest

from tools.test_install import verify_closure


def records(numbers):
    return [{"serviceClosed": n} for n in numbers] + [{"closedWindows": 5}]


def test_K11_04_K01_01_only_accept_all_five_confirmed_services():
    verify_closure(records([1, 2, 3, 4, 5]))


@pytest.mark.parametrize(
    "bad", [[], [1, 2, 3, 4], [1, 2, 3, 4, 4], [2, 1, 3, 4, 5], [True, 2, 3, 4, 5], [1, 2, 3, 4, 5, 6]]
)
def test_K11_04_reject_missing_out_of_order_and_repeated_services(bad):
    with pytest.raises(ValueError):
        verify_closure(records(bad))


@pytest.mark.parametrize("bad", [False, "5", 5.0, 4, 6])
def test_K11_04_require_the_main_process_too(bad):
    rows = records([1, 2, 3, 4, 5])
    rows[-1]["closedWindows"] = bad
    with pytest.raises(ValueError):
        verify_closure(rows)
