"""Preserve archive rounding, while disclosing a positive area rendered as zero."""

import base64
import io
from zipfile import ZipFile

import pytest
import tifffile as tif
from sa_tools.registry import execute
from test_change import Q, pair
from test_strip_grid import scaled


def fine_pair(size):
    files = pair()
    for image in files:
        b = io.BytesIO(base64.b64decode(image.content))
        with tif.TiffFile(b, mode="r+") as raster:
            raster.pages[0].tags[33550].overwrite((size, size, 0.0))
        image.content = base64.b64encode(b.getvalue()).decode()
    return files


@pytest.mark.parametrize("size", [0.0001, 0.0006, 0.001, 10.0])
@pytest.mark.parametrize("change", [False, True])
def test_K18_03_K01_03_rounded_area_warning_is_conditional(size, change):
    reply = (
        execute("rs.change", Q, fine_pair(size))
        if change
        else execute("rs.ndvi", {}, [scaled(size, size)])
    )
    assert not reply.error
    rows = reply.result["validity"]["rows"]
    for row in rows:
        assert row["area_m2"] == round(row["pixels"] * (size * size), 6)
    if change:
        with ZipFile(io.BytesIO(base64.b64decode(reply.result["archive"]))) as archive:
            text = archive.read("pixels.csv").decode()
            assert ("increase,1,0.0" in text) == (size < 0.001)
        assert reply.result["stats"]["area"] == 2 * (size * size)
    warnings = [x for x in reply.losses if "六位小数" in x]
    assert len(warnings) == int(size == 0.0001 or (change and size == 0.0006))
    if warnings:
        assert str(size * size) in warnings[0] and "像元数" in warnings[0]
