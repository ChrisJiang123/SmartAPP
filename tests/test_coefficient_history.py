"""Recheck the original calibration, not the rounded numbers in the saved summary."""

from unittest.mock import patch

import pytest
import tifffile as tif
from sa_tools.raster_sources import review_headers
from test_coefficient_recovery import corrected, tiny
from test_grid_metadata import thermal
from test_ndvi import scene
from test_pair_coefficients import image, misaligned
from test_zonal import parcels


def issue(source, reason, band=1):
    return {"source": source, "reason": reason, "band": band}


def test_K01_05_K18_03_pair_calibration_review_checks_only_the_requested_band():
    first = thermal(90, scale=1, offset=2**53)
    second = thermal(110, scale="1.0000000000000001", offset=2**53 + 1)
    expected = [issue("pair", "scale", 2), issue("pair", "offset", 2)]
    with patch.object(tif.TiffPage, "segments", side_effect=AssertionError("unexpected sample read")):
        for files in ([first, second], [second, parcels([(0, -20, 20, 0)]), first]):
            assert review_headers("change", files) == []
            assert review_headers("change", files, selected=(1,)) == []
            assert review_headers("change", files, selected=(2,)) == expected
        assert review_headers("change", misaligned(), selected=(1,)) == [issue("pair", "offset")]
        assert review_headers("change", corrected(), selected=(1,)) == []


@pytest.mark.parametrize("backwards", [False, True])
def test_K01_05_K18_03_unsafe_coefficients_name_the_period_without_disclosing_the_value(backwards):
    for files in (tiny(), [image("a.tif"), image("b.tif", scale="1_0")]):
        if backwards:
            files.reverse()
        expected = issue("before" if backwards else "after", "calibration")
        assert review_headers("change", files, selected=(1,)) == [expected]


def test_K01_05_K18_03_index_bands_can_have_different_gains_and_offsets():
    safe = scene(calibration=(("1.2", "3"), ("1.5", "4")))
    assert review_headers("ndvi", [safe], selected=(2, 1)) == []
    unsafe = scene(calibration=((1, "-1e-4000"), ("1_0", 2)))
    assert review_headers("ndvi", [unsafe]) == []
    assert review_headers("ndvi", [unsafe], selected=(2, 1)) == [
        issue("image", "calibration", 2),
        issue("image", "calibration", 1),
    ]
