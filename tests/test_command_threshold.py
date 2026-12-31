"""The command registry and the dialog must agree before an image is opened."""

from decimal import Decimal

import pytest
from sa_agent.change import threshold_value
from sa_spec import zh
from sa_spec.models import DetailedIssue
from sa_tools.registry import describe, execute, validate


@pytest.mark.parametrize("command", ["rs.change", "rs.zonal"])
@pytest.mark.parametrize(
    "number,notice",
    [
        ("5.0000000000000001", zh.PAIR_PRECISION),
        ("4.9999999999999999", zh.PAIR_PRECISION),
        ("0.00000099999999999999999", zh.PAIR_LIMIT),
        ("10000000000.0000001", zh.PAIR_LIMIT),
        ("-1E99999999", zh.PAIR_LIMIT),
        ("NaN", zh.PAIR_LIMIT),
        ("sNaN", zh.PAIR_LIMIT),
        ("Infinity", zh.PAIR_LIMIT),
    ],
)
def test_K03_01_K03_02_K18_03_decimal_rejected_before_io(command, number, notice):
    with pytest.raises(DetailedIssue) as problem:
        threshold_value(number)
    assert problem.value.notice == notice
    params = {"band": 1, "threshold": Decimal(number)}
    answer = execute(command, params, [])
    assert answer.error == "params" and answer.notices == [notice]
    assert not answer.result and answer.outcome == "projectUnchanged"


@pytest.mark.parametrize("command", ["rs.zonal", "rs.change"])
@pytest.mark.parametrize("number", ["5", "5.000", "5.000000000000001", "1.0E-6", "1E10", "3.0E-1"])
def test_K03_02_K18_03_same_value_as_original_decimal(command, number):
    params = {"band": 1, "threshold": Decimal(number)}
    after = validate(command, params).model_dump()["threshold"]
    assert type(after) is float and after == threshold_value(number)
    assert Decimal(str(after)) == params["threshold"]
    assert describe(command)["schema"]["properties"]["threshold"]["type"] == "number"


def test_K03_02_decimal_does_not_hide_invalid_band_or_allow_a_string():
    bad = execute("rs.zonal", {"band": 0, "threshold": Decimal("5.0000000000000001")}, [])
    assert bad.notices == [zh.PAIR_NUMBERS]
    text = execute("rs.change", {"band": 1, "threshold": "5.1"}, [])
    assert text.notices == [zh.PAIR_LIMIT]
