"""Only the full resolution image and the matching mask supply measurement samples."""

import base64
import io

import numpy as np
import pytest
import tifffile as tif
from sa_spec.models import File
from sa_tools.registry import execute


def pyramid(*, masked=True, overview=True, extra=None, reverse=False):
    output = io.BytesIO()
    with tif.TiffWriter(output) as writer:
        tags = [
            (33550, "d", 3, (5, 5, 0), False),
            (33922, "d", 6, (0, 0, 0, 500000, 3321000, 0), False),
            (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
        ]
        data = np.empty((8, 12, 2), dtype="uint16")
        data[:, :, 0] = 2
        data[:, :, 1] = 6
        writer.write(
            data, planarconfig="contig", metadata=None, photometric="minisblack", extratags=tags
        )
        items = []
        if masked:
            items.append((4, 8, 12))
        if overview:
            items.extend([(1, 4, 6), (1, 2, 3)])
        if masked and overview:
            items.extend([(5, 2, 3), (5, 4, 6)])
        if extra:
            items.append(extra)
        for kind, h, w in reversed(items) if reverse else items:
            if kind & 4:
                mask = np.zeros((h, w), dtype=bool)
                if kind == 4:
                    mask[1:, :] = True
                writer.write(mask, subfiletype=kind, photometric="mask", metadata=None)
            else:
                writer.write(
                    np.zeros((h, w, 2), dtype="uint16"),
                    subfiletype=kind,
                    photometric="minisblack",
                    planarconfig="contig",
                    metadata=None,
                )
    return File(name="缩略图.tif", content=base64.b64encode(output.getvalue()).decode())


@pytest.mark.parametrize("masked", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
def test_K18_03_RS_F02_ignore_reduced_pixels(masked, reverse):
    item = pyramid(masked=masked, reverse=reverse)
    plain = pyramid(masked=masked, overview=False)
    n = 84 if masked else 96
    report = execute("data.check", {}, [item])
    assert not report.error and not report.result["issues"]
    assert report.result["bands"]["layers"][0]["stats"]["valid"] == n
    assert any("缩略" in m for m in report.notices)
    desc = execute("rs.bands", {}, [item])
    assert desc.result["layers"][1]["stats"]["mean"] == 6
    assert any("缩略" in m for m in desc.notices)
    ndvi = execute("rs.ndvi", {"red_band": 1, "nir_band": 2}, [item])
    assert ndvi.result["count"] == n and any("缩略" in m for m in ndvi.notices)
    raw = tif.imread(io.BytesIO(base64.b64decode(ndvi.result["geotiff"])))
    assert raw.shape == (8, 12) and np.all(raw[np.isfinite(raw)] == 0.5)
    pair = execute("rs.check_pair", {"band": 1}, [item, plain])
    assert pair.result["width"] == 12 and any("缩略" in m for m in pair.notices)
    change = execute("rs.change", {"band": 2, "threshold": 1}, [plain, item])
    assert change.result["stats"]["valid"] == n and not change.result["count"]
    assert any("缩略" in m for m in change.notices)


@pytest.mark.parametrize(
    "extra", [(0, 8, 12), (0, 4, 6), (1, 8, 12), (1, 4, 6), (4, 8, 12), (5, 2, 2), (1, 9, 4)]
)
def test_K18_03_K01_03_never_skip_a_second_scene(extra):
    f = pyramid(extra=extra)
    assert execute("data.check", {}, [f]).error == "raster"
    assert execute("rs.ndvi", {"red_band": 1, "nir_band": 2}, [f]).error == "raster"
