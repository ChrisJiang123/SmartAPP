"""A nonempty class must not read as zero percent just because of display precision."""

import numpy as np
import pytest
from sa_tools.registry import execute
from test_ndvi import scene


def rare_red_invalid(missing=1):
    red = np.ones((1400, 1600), dtype="int16")
    nir = np.ones_like(red)
    # Use the scene's original red-only nodata marker in a signed array.
    red.flat[:missing] = -99
    return scene(red=red, nir=nir)


@pytest.mark.parametrize("missing", [0, 1, 2, 2240000 - 1])
def test_K18_03_K01_03_disclose_rounded_grid_percent(missing):
    reply = execute("rs.ndvi", {}, [rare_red_invalid(missing)])
    assert not reply.error
    data = reply.result
    rows = data["validity"]["rows"]
    n = 2240000
    assert data["stats"]["valid"] == n - missing
    assert [row["pixels"] for row in rows] == [n - missing, missing, 0, 0, 0, 0]
    assert [row["grid_percent"] for row in rows] == [
        round(100 * k / n, 4) for k in (n - missing, missing, 0, 0, 0, 0)
    ]
    for row, display in zip(rows, data["pixelReport"], strict=True):
        assert row["grid_percent"] == display[2]
    notes = [v for v in reply.losses if "占比" in v and "舍入" in v]
    assert len(notes) == int(missing in {1, n - 1})
