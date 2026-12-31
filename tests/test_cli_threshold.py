"""Check original JSON numerals, including exponent forms and escaped keys."""

import pytest
from sa_spec import zh
from test_cli import invoke


def images(tmp_path, command):
    names = ["前.tif", "后.tif"]
    if command == "rs.zonal":
        names.append("地块.geojson")
    return [str(tmp_path / name) for name in names]


@pytest.mark.parametrize("command", ["rs.change", "rs.zonal"])
@pytest.mark.parametrize(
    "token,notice",
    [
        ("5.0000000000000001", zh.PAIR_PRECISION),
        ("49999999999999999e-16", zh.PAIR_PRECISION),
        ("0.00000099999999999999999", zh.PAIR_LIMIT),
        ("10000000000.0000001", zh.PAIR_LIMIT),
    ],
)
def test_K03_02_K03_06_validate_whole_batch_before_io(tmp_path, command, token, notice):
    raw = r'[{"band":1,"threshold":1},{"band":1,"thre\u0073hold":' + token + "}]"
    files = images(tmp_path, command)
    for flags in [("--dry-run",), ()]:
        code, result = invoke(command, "--params", raw, "--input", *files, *flags)
        assert code == 1 and result == {"error": "params", "notices": [notice]}
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("command", ["rs.change", "rs.zonal"])
def test_K03_06_equivalent_decimal_forms_and_neighbours(tmp_path, command):
    numbers = ["1e-6", "10000000000.0", "5.00", "5.000000000000001", "5e0"]
    raw = "[" + ",".join('{"band":1,"threshold":' + x + "}" for x in numbers) + "]"
    code, result = invoke(command, "--params", raw, "--input", *images(tmp_path, command), "--dry-run")
    assert not code and result["dryRun"]
    assert [item["threshold"] for item in result["params"]] == [1e-6, 1e10, 5, 5.000000000000001, 5]
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "fragment",
    [
        r'5,"thresh\u006fld":6',
        "5e9999999999999999999999",
        '"5.0"',
        "NaN",
        "1e-400",
    ],
)
def test_K03_02_K03_06_malformed_threshold_is_a_json_error_reply(tmp_path, fragment):
    raw = '{"band":1,"threshold":' + fragment + "}"
    code, result = invoke(
        "rs.change", "--params", raw, "--input", *images(tmp_path, "rs.change"), "--dry-run"
    )
    assert code == 1 and result["error"] == "params" and "params" not in result
