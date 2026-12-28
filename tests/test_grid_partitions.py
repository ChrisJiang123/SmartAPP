"""Exhaust all small validity histograms without evaluating an image twice."""

from collections import Counter
from itertools import combinations_with_replacement

import pytest
from sa_data.pixel_table import NDVI, PAIR, change_table, ndvi_table
from sa_spec.models import Issue


def distributions(keys):
    for total in range(1, 15):
        for pixels in combinations_with_replacement(keys, total):
            row = Counter(pixels)
            yield total, {key: row[key] for key in keys}


def verify(table, total, values, digits):
    assert table["total"] == total
    assert table["nodata"] == total - values["valid"]
    assert [r["class"] for r in table["rows"]] == list(values)
    for row in table["rows"]:
        n = values[row["class"]]
        assert row["pixels"] == n and row["area_m2"] == 2.5 * n
        assert row["grid_percent"] == round(n * 100 / total, digits)


def test_K18_03_RS_D04_all_small_single_image_partitions():
    for total, counts in distributions(NDVI):
        stats = counts | {"total": total}
        if counts["valid"]:
            verify(ndvi_table(stats, total, 2.5), total, counts, 4)
        else:
            with pytest.raises(Issue, match="pixel_table"):
                ndvi_table(stats, total, 2.5)


def test_K18_03_all_small_temporal_pair_partitions():
    for total, counts in distributions(PAIR):
        valid = counts["valid"]
        stats = counts | {
            "stable": valid,
            "increase": 0,
            "decrease": 0,
            "changed": 0,
            "invalid": total - valid,
            "area": 0.0,
            "pixelArea": 2.5,
        }
        if valid:
            verify(change_table(stats, total), total, counts, 6)
        else:
            with pytest.raises(Issue, match="pixel_table"):
                change_table(stats, total)
