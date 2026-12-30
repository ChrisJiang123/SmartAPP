"""Historic subtraction review must not confuse rounding with a bad source."""

from unittest.mock import patch

import pytest
import tifffile as tif
from sa_tools.raster_sources import review_headers
from test_difference_positions import crossing
from test_integer_difference import scaled, scene
from test_integer_raster import images
from test_raster_nodata import raster
from test_zonal import parcels


def warning(band=1, row=1, column=1):
    return {"source": "pair", "reason": "difference", "band": band, "row": row, "column": column}


def test_K18_03_RS_D04_K01_05_review_only_when_a_band_is_specified():
    files = scene(1, 2**56)
    with patch.object(tif.TiffPage, "segments", side_effect=AssertionError("pixel read")):
        assert review_headers("change", files) == []
    item = parcels([(0, -20, 20, 0)])
    for a, b in (files, files[::-1]):
        assert review_headers("change", [a, item, b], selected=(1,)) == [warning()]
    for values in ((0, 2**56), (8, 2**56), (2**56, 2**56)):
        assert review_headers("change", scene(*values), selected=(1,)) == []


@pytest.mark.parametrize("reverse", [True, False])
def test_K01_05_K18_03_report_original_position_and_count_each_decode_once(monkeypatch, reverse):
    files = [crossing(1, "int16", "a.tif"), crossing(2**56, "uint64", "b.tif")]
    if reverse:
        files.reverse()
    calls = []
    original = tif.TiffPage.segments

    def read(page, *args, **kwargs):
        calls.append(page.dtype.kind)
        return original(page, *args, **kwargs)

    monkeypatch.setattr(tif.TiffPage, "segments", read)
    assert review_headers("change", files, selected=(1,)) == []
    assert sorted(calls) == ["i", "u"]
    calls.clear()
    assert review_headers("change", files, selected=(2,)) == [warning(2, 259, 261)]
    assert sorted(calls) == ["i", "u"]


def test_K01_05_RS_D04_not_a_difference_if_missing_misaligned_or_unreadable():
    files = [scaled(1, "a.tif", nodata=("1",)), scaled(2**56, "b.tif")]
    assert review_headers("change", files, selected=(1,)) == []
    shifted = raster(dtype="uint64", values=((1, 2, 3), (4, 5, 6)))
    assert review_headers("change", [shifted, files[1]], selected=(1,)) == [
        {"source": "pair", "reason": "grid"}
    ]
    _, bad = images(2**56, 6, "uint64")
    assert review_headers("change", [files[0], bad], selected=(1,)) == [
        {"source": "after", "reason": "integer", "band": 1}
    ]


def test_K01_05_K18_03_explicit_review_is_cancellable_in_the_second_image():
    class Stop(Exception):
        pass

    steps = []

    def stop(index):
        steps.append(index)
        if len(steps) == 2:
            raise Stop

    with pytest.raises(Stop):
        review_headers("change", scene(1, 2**56), selected=(1,), step=stop)
    assert steps == [1, 1]
