"""Only the saved threshold can resolve a historical rounding risk."""

from unittest.mock import patch

import pytest
import tifffile as tif
from sa_data.pair_review import HistoricalDifference
from sa_tools.raster_sources import review_headers
from test_scale_positions import planes
from test_scale_threshold import scaled_pair
from test_zonal import parcels


def finding(band=1, row=2, column=2):
    return {"source": "pair", "reason": "threshold", "band": band, "row": row, "column": column}


@pytest.mark.parametrize(
    ("units", "scale", "threshold"),
    [(3, "0.3", 0.9), (7, "-0.7", 4.9), (1, "0.99999999999999999", 1)],
)
def test_K01_05_K18_03_RS_D04_recheck_threshold_only_on_integer_pairs(units, scale, threshold):
    first, last = scaled_pair(units, scale)
    for pair in ([first, last], [last, parcels([(0, -20, 20, 0)]), first]):
        assert review_headers("change", pair, selected=(1,), threshold=threshold) == [finding()]
        assert review_headers("change", pair, selected=(1,), threshold=threshold * 2) == []
    floating = scaled_pair(units, scale, dtype="float32")[0]
    unit = scaled_pair(units, "1")
    with patch.object(tif.TiffPage, "segments", side_effect=AssertionError("unneeded scan")):
        assert review_headers("change", [first, last], selected=(1,)) == []
        assert review_headers("change", [floating, last], selected=(1,), threshold=threshold) == []
        assert review_headers("change", unit, selected=(1,), threshold=threshold) == []
        clash = review_headers("change", [first, unit[1]], selected=(1,), threshold=threshold)
        assert clash == [{"source": "pair", "reason": "scale", "band": 1}]


def test_K01_05_K18_03_RS_D04_mixed_integer_sources_and_skipped_pixels():
    pair = planes(13)
    assert review_headers("change", pair, selected=(1,), threshold=0.9) == []
    assert review_headers("change", pair, selected=(2,), threshold=0.9) == [finding(2, 258, 260)]
    assert review_headers("change", planes(14), selected=(2,), threshold=0.9) == []


@pytest.mark.parametrize("operation", ["__init__", "add"])
def test_K01_05_K18_03_memory_failure_cannot_report_a_clear_threshold(operation):
    pair = scaled_pair(3, "0.3")
    with patch.object(HistoricalDifference, operation, side_effect=MemoryError):
        assert review_headers("change", pair, selected=(1,), threshold=0.9) == [
            {"source": "pair", "reason": "memory"}
        ]
