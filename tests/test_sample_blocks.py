"""A separate-plane block stores one channel, a contiguous one stores each channel once."""

import base64
import io

import numpy as np
import pytest
import tifffile as tif
from sa_data import bands
from sa_spec.models import File
from sa_tools.registry import execute


def stack(planar, strips, count=5, extra=0):
    source = np.ones((count, 24, 35), dtype=np.uint16)
    source[-1] = 3 + extra
    out = io.BytesIO()
    tif.imwrite(
        out,
        source if planar == "separate" else np.moveaxis(source, 0, 2),
        photometric="minisblack",
        planarconfig=planar,
        metadata=None,
        compression="deflate",
        extratags=[
            (33550, "d", 3, (5, 5, 0), False),
            (33922, "d", 6, (0, 0, 0, 500000, 3321000, 0), False),
            (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
        ],
        **({"rowsperstrip": 9} if strips else {"tile": (32, 16)}),
    )
    return File(name=f"波段{extra}.tif", content=base64.b64encode(out.getvalue()).decode())


@pytest.mark.parametrize("planar", ["separate", "contig"])
@pytest.mark.parametrize("strips", [True, False])
def test_K18_03_RS_F02_exact_decoded_tile_bytes(monkeypatch, planar, strips):
    files = [stack(planar, strips, extra=i) for i in (0, 2)]
    size = (9 * 35 if strips else 32 * 16) * 2 * (1 if planar == "separate" else 5)
    for limit in [size, size - 1]:
        monkeypatch.setattr(bands, "MAX_BLOCK", limit)
        for name, q, n in [
            ("rs.bands", {}, 1),
            ("rs.ndvi", {"red_band": 1, "nir_band": 5}, 1),
            ("rs.check_pair", {"band": 5}, 2),
            ("rs.change", {"threshold": 1, "band": 5}, 2),
        ]:
            result = execute(name, q, files[:n])
            if limit < size:
                assert result.error == "raster_block" and not result.result
            else:
                assert not result.error
                if name == "rs.change":
                    assert result.result["stats"]["increase"] == 24 * 35
