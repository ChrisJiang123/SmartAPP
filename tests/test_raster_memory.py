"""Exceed archived dimensions independently and retain exact source positions."""

import base64
import io

import numpy as np
import pytest
import tifffile as tif
from sa_data import memory
from sa_spec.models import File
from sa_tools.registry import execute
from test_change import Q
from test_ndvi import scene


def plane(width, height, bands=2, delta=0):
    samples = np.empty((bands, height, width), dtype=np.uint8)
    samples[:] = 1
    samples[-1] = 3 + delta
    samples[-1, -1, -1] = 1 + delta
    output = io.BytesIO()
    tif.imwrite(
        output,
        samples,
        planarconfig="separate",
        photometric="minisblack",
        metadata=None,
        compression="deflate",
        tile=(256, 256),
        extratags=[
            (33550, "d", 3, (1.0, 1.0, 0.0), False),
            (33922, "d", 6, (0.0, 0.0, 0.0, 500000.0, 3321000.0, 0.0), False),
            (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
        ],
    )
    return File(name=f"样例{delta}.tif", content=base64.b64encode(output.getvalue()).decode())


@pytest.mark.parametrize(("width", "height", "bands"), [(16385, 2, 2), (2, 16385, 2), (9, 12, 33)])
def test_K18_03_RS_F02_long_grid_and_many_bands(width, height, bands):
    f = plane(width, height, bands)
    reply = execute("rs.ndvi", {"red_band": 1, "nir_band": bands}, [f])
    assert not reply.error and reply.result["analysis"] == "ndvi"
    assert reply.result["count"] == width * height
    result = tif.imread(io.BytesIO(base64.b64decode(reply.result["geotiff"])))
    assert result.shape == (height, width)
    assert result[-1, -1] == 0 and np.all(result.ravel()[:-1] == 0.5)


def test_K18_03_long_pair_last_band_and_last_pixel():
    scenes = [plane(16385, 2, 2, i) for i in (0, 6)]
    reply = execute("rs.change", {"threshold": 5, "band": 2}, scenes)
    assert not reply.error
    assert reply.result["stats"]["increase"] == 32770


@pytest.mark.parametrize("free", [1, None])
def test_K01_03_K18_03_insufficient_memory_precedes_full_layer_allocation(monkeypatch, free):
    def available():
        if free is None:
            raise OSError
        return free

    f = scene()
    monkeypatch.setattr(memory, "available", available)
    assert execute("rs.ndvi", {}, [f]).error == "raster_memory"


def test_K01_03_K18_03_pair_header_can_be_checked_without_reading_whole_layers(monkeypatch):
    files = [plane(600, 800, 2, i) for i in (0, 6)]
    monkeypatch.setattr(memory, "available", lambda: 600 * 800)

    def stop(*args):
        pytest.fail("full-layer allocation should have been blocked")

    monkeypatch.setattr("sa_data.change.read_band", stop)
    assert execute("rs.check_pair", {"band": 1}, files).outcome == "unchanged"
    assert execute("rs.change", Q, files).error == "raster_memory"
