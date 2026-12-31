"""Distances in metres use their original numeric value at the command boundary."""

import json
from decimal import Decimal

import pytest
from sa_spec import zh
from sa_tools.registry import describe, execute, validate
from test_cli import invoke
from test_gis import Q
from test_radius_precision import BELOW, ROUNDED

CASES = [
    ("gis.near", Q),
    ("gis.buffer", Q),
    ("gis.buffer_projection", {"source": 4490}),
]


@pytest.mark.parametrize("command,template", CASES)
@pytest.mark.parametrize("value", [ROUNDED, "500.00000000000001", "49999999999999997e-14"])
def test_K03_02_no_radius_rounding_before_io(command, template, value):
    params = template | {"radius": Decimal(value)}
    rejected = execute(command, params, [])
    assert rejected.error == "params" and rejected.notices == [zh.RADIUS_PRECISION]
    assert not rejected.result and rejected.outcome == "projectUnchanged"
    assert describe(command)["schema"]["properties"]["radius"]["type"] == "number"


@pytest.mark.parametrize("command,template", CASES)
@pytest.mark.parametrize("value", [Decimal("sNaN"), Decimal("NaN"), Decimal("Infinity"), True, "15"])
def test_K03_02_nonfinite_or_wrong_type_is_invalid(command, template, value):
    reply = execute(command, template | {"radius": value}, [])
    assert reply.error == "params" and not reply.result


@pytest.mark.parametrize("command,template", CASES)
def test_K03_06_original_distance_checked_for_whole_batch(tmp_path, command, template):
    params = dict(template)
    params.pop("radius", None)
    prefix = json.dumps(params)[:-1] + ',"radius":'
    bad = "[" + prefix + BELOW + "}," + prefix + ROUNDED + "}]"
    paths = [str(tmp_path / name) for name in ("点.geojson", "地块.geojson")]
    for flags in [("--dry-run",), ()]:
        status, error = invoke(command, "--params", bad, "--input", *paths, *flags)
        assert status == 1 and error == {"error": "params", "notices": [zh.RADIUS_PRECISION]}
    good = "[" + ",".join(prefix + n + "}" for n in ["0.0100", BELOW, "5e2", "50000.0"]) + "]"
    code, response = invoke(command, "--params", good, "--input", *paths, "--dry-run")
    assert code == 0 and response["dryRun"]
    assert [q["radius"] for q in response["params"]] == [0.01, float(BELOW), 500, 50000]
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("command,template", CASES[1:])
@pytest.mark.parametrize("value", ["50000.000000000001", "0.00999999999999999999"])
def test_K03_02_never_round_into_buffer_bounds(command, template, value):
    reply = execute(command, template | {"radius": Decimal(value)}, [])
    assert reply.error == "params" and not reply.result


def test_K03_02_integer_distances_remain_exact_even_above_float_range():
    assert validate("gis.near", Q | {"radius": 2**53}).model_dump()["radius"] == 2**53
    for value in (2**53 + 1, 10**400):
        reply = execute("gis.near", Q | {"radius": value}, [])
        assert reply.error == "params" and not reply.result
