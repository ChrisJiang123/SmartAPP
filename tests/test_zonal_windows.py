"""A matching grand total cannot compensate for absent or double-counted tiles."""

import numpy as np
import pytest
from sa_data.ndvi import Grid
from sa_data.zonal import FIELDS, Zonal
from sa_spec.models import Issue
from sa_tools.registry import execute
from test_zonal import PARAMS, pair, parcels


def zones():
    grid = Grid(4547, [500000, 3320980, 500040, 3321000], 10, 10)
    return Zonal(parcels([(0, -20, 15, 0), (15, -20, 30, 0)]), 4547, grid, 4, 2)


def stats(count=8):
    return dict.fromkeys(FIELDS, 0) | {
        "pixelArea": 100,
        "stable": count,
        "valid": count,
        "changed": 0,
        "invalid": 0,
    }


def block(h=2, w=2):
    return np.zeros((h, w), dtype=np.uint8)


def test_K18_03_nonsequential_edges_and_duplicate_tile():
    z = zones()
    z.add(2, 0, block(), block())
    with pytest.raises(Issue, match="zonal_window"):
        z.add(1, 1, block(1, 2), block(1, 2))
    z.add(0, 1, block(1, 2), block(1, 2))
    z.add(0, 0, block(1, 2), block(1, 2))
    result = z.finish(stats())
    assert result["shared"] == 2 and result["outside"]["pixels"] == 2
    assert [r["pixels"] for r in result["rows"]] == [4, 2]


@pytest.mark.parametrize(
    "x,y,shape",
    [
        (-1, 0, (2, 2)),
        (0, -1, (1, 1)),
        (1.5, 0, (1, 1)),
        (True, 1, (1, 1)),
        (3, 1, (2, 1)),
        (0, 0, (2, 5)),
        (0, 0, (0, 1)),
        (2, 0, (1, 0)),
    ],
)
def test_K18_03_bad_window_coordinates(x, y, shape):
    z = zones()
    with pytest.raises(Issue, match="zonal_window"):
        z.add(x, y, block(*shape), block(*shape))


@pytest.mark.parametrize(
    "change,invalid",
    [
        (block(1, 1), block()),
        (block().ravel(), block().ravel()),
        (block().astype(float), block()),
        (block(), block().astype(float)),
        (block() + 255, block()),
        (block() + 3, block()),
        (block() + 1, block() + 1),
        (block() + 255, block() + 4),
    ],
)
def test_K18_03_bad_classes_or_invalidity_reject_entire_tile(change, invalid):
    z = zones()
    with pytest.raises(Issue, match="zonal_flags"):
        z.add(0, 0, change, invalid)
    z.add(0, 0, block(2, 4), block(2, 4))
    assert sum(r["valid"] for r in z.finish(stats())["rows"]) == 6


def test_K18_03_even_plausible_totals_cannot_hide_gap():
    z = zones()
    z.add(0, 0, block(), block())
    with pytest.raises(Issue, match="zonal_incomplete"):
        z.finish(stats(4))


@pytest.mark.parametrize("field", ["stable", "valid", "invalid", "changed", "unowned", "excess"])
def test_K18_03_counts_and_boundary_ownership(field):
    z = zones()
    z.add(0, 0, block(2, 4), block(2, 4))
    actual = stats()
    if field == "unowned":
        z.shared[0] += 1
    elif field == "excess":
        z.shared[1] = 5
    else:
        actual[field] += 1
    with pytest.raises(Issue, match="zonal_balance"):
        z.finish(actual)


def test_K18_03_missing_tile_does_not_publish(monkeypatch):
    monkeypatch.setattr(Zonal, "add", lambda *args: None)
    r = execute("rs.zonal", PARAMS, [*pair(), parcels([(0, -20, 25, 0)])])
    assert r.error == "zonal_incomplete" and not r.result
