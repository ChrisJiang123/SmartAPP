"""Check tile seams against an analytic rectangle and hole, independent of polygon predicates."""

import numpy as np
import pytest
from sa_tools.registry import execute
from test_change import single
from test_gis import layer


def ring(x1, y1, x2, y2):
    return [[500000 + x, 3321000 - y] for x, y in [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]]


@pytest.mark.parametrize("height,width", [(257, 257), (258, 514), (513, 260)])
@pytest.mark.parametrize("boundary", [2555, 2560, 2565])
def test_K18_03_pixel_seam_oracle(height, width, boundary):
    row, col = np.indices((height, width))
    x, y = col * 10 + 5, row * 10 + 5
    before = ((row + col * 3) % 30 + 40).astype("uint8")
    after = (before + (13 * col + row * 7) % 21 - 10).astype("uint8")
    before[(col + row) % 17 == 0] = 255
    after[(row + 2 * col) % 23 == 0] = 255
    invalid_a = before == 255
    invalid_b = after == 255
    valid = ~(invalid_a | invalid_b)
    delta = after.astype("int16") - before.astype("int16")
    # Pixel centres on the internal ring still touch the polygon.
    inside_hole = (x > 25) & (x < 95) & (y > 105) & (y < 205)
    left = (x <= boundary) & ~inside_hole
    east = max(boundary + 10, width * 10 - 20)
    right = (x > boundary) & (x <= east)
    frame = layer(
        "测试面",
        "Polygon",
        [
            [ring(0, 0, boundary, height * 10), ring(25, 105, 95, 205)[::-1]],
            [ring(boundary, 0, east, height * 10)],
        ],
    )
    response = execute(
        "rs.zonal",
        {"band": 1, "threshold": 5, "source": 4547},
        [single(before), single(after, name="后期.tif"), frame],
    )
    assert not response.error
    result = response.result["zonal"]
    assert result["shared"] == int(np.sum(x == boundary))
    for stats, included in zip(
        [*result["rows"], result["outside"]], [left, right, ~(left | right)], strict=True
    ):
        assert stats["pixels"] == np.count_nonzero(included)
        assert stats["valid"] == np.count_nonzero(included & valid)
        assert stats["increase"] == np.count_nonzero(included & valid & (delta >= 5))
        assert stats["decrease"] == np.count_nonzero(included & valid & (delta <= -5))
        assert stats["stable"] == np.count_nonzero(included & valid & (abs(delta) < 5))
        assert stats["beforeInvalid"] == np.count_nonzero(included & invalid_a & ~invalid_b)
        assert stats["afterInvalid"] == np.count_nonzero(included & invalid_b & ~invalid_a)
        assert stats["bothInvalid"] == np.count_nonzero(included & invalid_a & invalid_b)
