"""Check overlap detection against an independent per-cell history for every tile order."""

from itertools import permutations

import numpy as np
import pytest
from sa_data.ndvi import Grid
from sa_data.zonal import Zonal
from sa_spec.models import Issue
from test_zonal import parcels
from test_zonal_windows import block, stats, zones


class TrackedWindows(list):
    def __init__(self):
        super().__init__()
        self.visits = 0

    def __iter__(self):
        for value in super().__iter__():
            self.visits += 1
            yield value


def test_K18_03_ordered_edge_tiles_do_not_scan_every_previous_window():
    width, height = 129, 67
    grid = Grid(4547, [500000, 3321000 - height, 500000 + width, 3321000], 1, 1)
    z = Zonal(parcels([(0, -20, 15, 0)]), 4547, grid, width, height)
    log = TrackedWindows()
    z.windows = log
    for y in range(0, height, 4):
        for x in range(0, width, 4):
            tile = block(min(height - y, 4), min(width - x, 4))
            z.add(x, y, tile, tile)
    assert log.visits <= len(log)
    assert z.covered == width * height and z.counts.sum() == width * height
    with pytest.raises(Issue, match="zonal_window"):
        z.add(0, 0, block(1, 1), block(1, 1))
    assert z.covered == width * height


@pytest.mark.parametrize(
    "order", list(permutations([(0, 0, 1, 1), (1, 0, 3, 1), (0, 1, 2, 1), (2, 1, 2, 1)]))
)
def test_K18_03_return_to_previous_row_never_forgets_an_overlap(order):
    z = zones()
    covered = np.zeros((2, 4), dtype=bool)
    for x, y, w, h in order:
        data = block(h, w)
        z.add(x, y, data, data)
        covered[y : y + h, x : x + w] = True
        snapshot = (len(z.windows), z.covered, z.counts.copy(), z.shared.copy(), z.centres.copy())
        for top in range(2):
            for left in range(4):
                for bottom in range(top + 1, 3):
                    for right in range(left + 1, 5):
                        if covered[top:bottom, left:right].any():
                            item = block(bottom - top, right - left)
                            with pytest.raises(Issue, match="zonal_window"):
                                z.add(left, top, item, item)
        assert snapshot[:2] == (len(z.windows), z.covered)
        for expected, actual in zip(snapshot[2:], (z.counts, z.shared, z.centres), strict=True):
            np.testing.assert_array_equal(expected, actual)
    result = z.finish(stats())
    assert result["outside"]["pixels"] == 2 and result["shared"] == 2
    assert [row["pixels"] for row in result["rows"]] == [4, 2]


def test_K18_03_tall_window_overlaps_later_row_despite_short_neighbor():
    z = zones()
    for x, y, h in [(0, 0, 2), (1, 0, 1)]:
        z.add(x, y, block(h, 1), block(h, 1))
    with pytest.raises(Issue, match="zonal_window"):
        z.add(0, 1, block(1, 2), block(1, 2))
    assert z.covered == 3
