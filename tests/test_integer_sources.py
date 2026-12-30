"""Only an explicit precision review can read the selected integer samples."""

from unittest.mock import patch

import pytest
import tifffile as tif
from sa_tools.raster_sources import review_headers
from test_integer_periods import multichannel
from test_integer_raster import images
from test_ndvi import scene
from test_raster_nodata import raster
from test_zonal import parcels


def test_K18_03_K01_05_RS_D04_read_only_the_requested_integer_inputs():
    good, bad = images(2**56, 6, "uint64")
    index = scene()
    with patch.object(tif.TiffPage, "segments", side_effect=AssertionError("unexpected pixel read")):
        assert review_headers("change", [good, bad]) == []
        assert review_headers("change", [raster(), raster()], selected=(1,)) == []
        assert review_headers("ndvi", [index], selected=(1, 2)) == []
    item = parcels([(0, -20, 20, 0)])
    for files, role in (([good, item, bad], "after"), ([bad, good, item], "before")):
        warnings = review_headers("change", files, selected=(1,))
        assert warnings == [{"source": role, "reason": "integer", "band": 1}]
        assert ".tif" not in str(warnings) and str(2**56) not in str(warnings)


@pytest.mark.parametrize("layout", ["contig", "separate"])
def test_K01_05_RS_D04_review_band_mask_and_layer_order(layout):
    case = multichannel(layout, True, bad=3)
    masked = multichannel(layout, False, bad=3, masked=True)
    assert review_headers("ndvi", [case], selected=(1, 2)) == []
    assert review_headers("ndvi", [masked], selected=(3, 1)) == []
    assert review_headers("ndvi", [case], selected=(3, 1)) == [
        {"source": "image", "reason": "integer", "band": 3}
    ]
    assert review_headers("ndvi", [case], selected=(1, 4)) == [{"source": "image", "reason": "inputs"}]


def test_K18_03_K01_05_RS_D04_keep_input_and_pixel_issues_separate():
    _, bad = images(2**56, 6, "uint64")
    assert review_headers("change", [raster("256"), bad], selected=(1,)) == [
        {"source": "before", "reason": "nodata"},
        {"source": "after", "reason": "integer", "band": 1},
    ]
    with patch.object(tif.TiffPage, "segments", side_effect=ValueError("private")):
        assert review_headers("change", [bad, bad], selected=(1,)) == [
            {"source": "before", "reason": "read"},
            {"source": "after", "reason": "read"},
        ]


def test_K01_05_K18_03_review_can_stop_before_finishing_a_large_scene():
    class Cancelled(Exception):
        pass

    steps = []

    def stop(index):
        steps.append(index)
        if len(steps) == 2:
            raise Cancelled

    with pytest.raises(Cancelled):
        review_headers("ndvi", [multichannel("contig", True)], selected=(1, 3), step=stop)
    assert steps == [1, 1]
