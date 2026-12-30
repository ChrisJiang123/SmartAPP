"""Exercise both sides of the exact cutoff, using rational arithmetic as the oracle."""

import math
from decimal import Decimal, localcontext
from fractions import Fraction

import numpy as np
import pytest
from sa_data.pair_review import integer_cutoff
from sa_tools.registry import execute
from test_scale_threshold import layer, scaled_pair


def test_RS_D04_K18_03_integer_threshold_preserves_which_side_each_value_falls_on():
    scales = [
        "0.3",
        "-0.7",
        "1.1102230246251565e-16",
        "1.11022302462515657e-16",
        "-0.0000000000000000001084202172485504434",
        "0.999999999999999999999999999999999999999999999999999999999999",
        "1.000000000000000000000000000000000000000000000000001",
        "1e-320",
        "-1e308",
    ]
    for scale in scales:
        for threshold in [0.000001, 0.3, 0.9, 1.0, 4.9, 1.0e10]:
            with localcontext() as context:
                context.prec = 3
                boundary = integer_cutoff(Decimal(scale), threshold)
            exact = Fraction(str(threshold))
            ratio = abs(Fraction(scale))
            low = math.ceil(exact / ratio)
            samples = {0, 1, 2, 2**53, 2**63, 2**64, 2**64 + 2**62}
            if low < 2**65:
                rounded = float(low)
                for point in (rounded, math.nextafter(rounded, 0), math.nextafter(rounded, math.inf)):
                    samples.add(int(point))
            for value in samples:
                assert int(float(value)) == value
                assert (float(value) >= boundary) == (value * ratio >= exact)


def test_RS_D04_K18_03_rounding_the_raw_boundary_down_would_include_an_extra_cell():
    scale = "1.1102230246251565e-16"
    assert math.ceil(1 / Fraction(scale)) == 2**53 + 1
    q = {"band": 1, "threshold": 1}
    for units, counted in ((2**53 - 1, 0), (2**53, None), (2**53 + 2, 1)):
        result = execute("rs.change", q, scaled_pair(units, scale, dtype="uint64"))
        if counted is None:
            assert result.error == "raster" and "比例" in result.notices[0]
        else:
            assert not result.error and result.result["stats"]["changed"] == counted


def planes(last):
    left = np.full((258, 260, 2), 10, dtype="uint16")
    right = np.full((258, 260, 2), 10, dtype="int16")
    left[0, 0, 1] = left[256, 256:259, 1] = 99
    right[0, 0, 1] = right[256, 256:259, 1] = 96
    right[257, 259, 1] = last
    right[1, 1, 0] = 13
    return [
        layer("甲.tif", left, "-0.3", dtype="uint16", index=1, missing=("99",)),
        layer("乙.tif", right, "-0.30", dtype="int16", index=1),
    ]


@pytest.mark.parametrize("reverse", [True, False])
def test_RS_D04_K18_03_only_valid_cells_in_the_selected_layer_can_block_publication(reverse):
    for last in (12, 13, 14):
        pair = planes(last)
        if reverse:
            pair.reverse()
        first = execute("rs.change", {"band": 1, "threshold": 0.9}, pair)
        assert not first.error and first.result["stats"]["changed"] == 1
        second = execute("rs.change", {"band": 2, "threshold": 0.9}, pair)
        if last == 13:
            assert second.error == "raster" and not second.result
            assert all(x in second.notices[0] for x in ("第 2 层", "第 258 行", "第 260 列"))
        else:
            assert not second.error
            stats = second.result["stats"]
            assert stats["invalid"] == 4 and stats["changed"] == int(last == 14)
            assert stats["increase" if reverse else "decrease"] == int(last == 14)
