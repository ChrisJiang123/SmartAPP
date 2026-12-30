"""The same token must have an unambiguous meaning before index or change analysis."""

import pytest
from sa_tools.registry import execute
from test_ndvi import scene
from test_pair_coefficients import image


@pytest.mark.parametrize(
    ("field", "text"),
    [
        ("offset", "1_0"),
        ("offset", "-1e-4000"),
        ("offset", "1e-4000"),
        ("offset", "&#xFF11;"),
        ("scale", "1_0"),
        ("scale", "1e1_0"),
        ("scale", "1e-4000"),
        ("scale", "&#xFF11;"),
    ],
)
def test_K18_03_RS_D04_invalid_calibration_must_not_be_treated_as_a_number(field, text):
    options = {field: text}
    files = [image(name, **options) for name in ("前期.tif", "后期.tif")]
    assert not execute("rs.check_pair", {"grid_only": True}, files).error
    for command, args in [("rs.check_pair", {"band": 1}), ("rs.change", {"band": 1, "threshold": 1})]:
        reply = execute(command, args, files)
        assert reply.error == "calibration" and not reply.result
        assert reply.notices and "第 1 层" in reply.notices[0]
        if "4000" in text:
            assert ("偏移" if field == "offset" else "比例") in reply.notices[0]
            assert "零" in reply.notices[0]


@pytest.mark.parametrize("factor", [("1_0", 0), (1, "1_0"), (1, "1e-4000"), (1, "１")])
def test_K18_03_RS_D04_index_rejects_invalid_selected_coefficients(factor):
    for bands in ((factor, (1, 0)), ((1, 0), factor)):
        reply = execute("rs.ndvi", {}, [scene(calibration=bands)])
        assert reply.error == "calibration" and not reply.result


@pytest.mark.parametrize("offset", ["-0", "+0e-4000", " .000E-200 ", "1e-320", "-.125"])
def test_K18_03_signed_zero_and_finite_decimal_offsets(offset):
    files = [image(name, "+1.e0", offset) for name in ("前期.tif", "后期.tif")]
    reply = execute("rs.check_pair", {"band": 1}, files)
    assert not reply.error and reply.result["offset"] == float(offset)
    reply = execute("rs.change", {"band": 1, "threshold": 1}, files)
    assert not reply.error and not reply.result["stats"]["changed"]
