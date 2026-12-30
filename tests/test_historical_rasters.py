"""A historical checksum can agree while the source metadata is unusable."""

import pytest
import tifffile as tif
from sa_tools.raster_sources import review_headers
from test_ndvi import scene
from test_raster_nodata import raster
from test_raster_replacement import replacements
from test_zonal import parcels


def test_K18_03_K01_05_check_header_order_without_reading_pixels_or_exposing_names(monkeypatch):
    bad, dupe, good = replacements()
    item = parcels([(0, -20, 20, 0)])
    index = scene()

    def fail(*args, **kwargs):
        pytest.fail("核对标签时不应解码影像像元")

    monkeypatch.setattr(tif.TiffPage, "asarray", fail)
    monkeypatch.setattr(tif.TiffPage, "segments", fail)
    assert review_headers("ndvi", [index]) == []
    assert review_headers("change", [item, raster(), good]) == []
    assert review_headers("change", [bad, item, dupe]) == [
        {"source": "before", "reason": "nodata"},
        {"source": "after", "reason": "grid"},
    ]
    assert review_headers("change", [dupe, bad]) == [
        {"source": "before", "reason": "grid"},
        {"source": "after", "reason": "nodata"},
    ]


@pytest.mark.parametrize("issue", ["nodata", "grid"])
def test_RS_D04_K01_05_single_image_warning_does_not_guess_an_input_period(issue):
    wrong = raster(
        "256" if issue == "nodata" else "255",
        name="私有.tiff",
        values=(((0, 10), (32, 11)), ((7, 2), (8, 14))),
        extra=[] if issue == "nodata" else [(33550, "d", 3, (20.0, 20.0, 0.0), False)],
    )
    assert review_headers("ndvi", [wrong]) == [{"source": "image", "reason": issue}]


def test_K01_05_K18_03_ambiguous_file_roles_cannot_be_certified():
    assert review_headers("change", [raster()]) == [{"source": "batch", "reason": "inputs"}]
    assert review_headers("ndvi", [raster(), raster()]) == [{"source": "batch", "reason": "inputs"}]
    assert review_headers(
        "change", [raster(), raster(name="私有.tif").model_copy(update={"content": "AA=="})]
    ) == [{"source": "after", "reason": "read"}]
