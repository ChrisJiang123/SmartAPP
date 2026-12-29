"""Only request internal mask blocks that intersect the source samples."""

import base64
import io

import numpy as np
import pytest
import tifffile as tif
from sa_spec.models import File
from sa_tools.registry import execute


def pattern(height=123, width=157, *, planar="contig", strips=False, mask_strips=False, delta=0):
    out = io.BytesIO()
    tags = [
        (33550, "d", 3, (5, 5, 0), False),
        (33922, "d", 6, (0, 0, 0, 500000, 3321000, 0), False),
        (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
    ]
    y, x = np.indices((height, width))
    visible = (3 * y + x + delta) % 7 != 0
    visible[-1, -1] = False
    red = 1 + ((x + 2 * y) % 6)
    image = np.stack([red, red * 3 + delta], axis=0 if planar == "separate" else -1)
    with tif.TiffWriter(out) as writer:
        writer.write(
            image.astype("uint16"),
            planarconfig=planar,
            metadata=None,
            photometric="minisblack",
            compression="deflate",
            extratags=tags,
            **({"rowsperstrip": 13} if strips else {"tile": (32, 48)}),
        )
        writer.write(
            visible,
            subfiletype=4,
            photometric="mask",
            compression="deflate",
            metadata=None,
            **({"rowsperstrip": 7} if mask_strips else {"tile": (16, 32)}),
        )
    return File(name=f"内掩膜{delta}.tif", content=base64.b64encode(out.getvalue()).decode()), visible


@pytest.mark.parametrize("planar", ["separate", "contig"])
@pytest.mark.parametrize("strips", [True, False])
@pytest.mark.parametrize("mask_strips", [True, False])
def test_K18_03_RS_F02_no_full_mask_for_statistics_or_analysis(monkeypatch, planar, strips, mask_strips):
    f, valid = pattern(planar=planar, strips=strips, mask_strips=mask_strips)
    original = tif.TiffPage.asarray

    def guard(self, *args, **kwargs):
        if self.is_mask:
            pytest.fail("whole mask read")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(tif.TiffPage, "asarray", guard)
    checked = execute("data.check", {}, [f])
    assert not checked.error and not checked.result["issues"]
    for row in checked.result["bands"]["layers"]:
        assert row["stats"]["valid"] == valid.sum()
    ndvi = execute("rs.ndvi", {"red_band": 1, "nir_band": 2}, [f])
    assert not ndvi.error and ndvi.result["count"] == valid.sum()
    cells = tif.imread(io.BytesIO(base64.b64decode(ndvi.result["geotiff"])))
    assert np.array_equal(np.isfinite(cells), valid)
    assert np.all(cells[valid] == 0.5)


def test_K18_03_RS_F02_pair_of_oblique_masks():
    first, a = pattern(planar="separate")
    second, b = pattern(delta=2, mask_strips=True)
    change = execute("rs.change", {"threshold": 1, "band": 2}, [first, second])
    assert not change.error
    stats = change.result["stats"]
    assert stats["valid"] == stats["increase"] == np.count_nonzero(a & b)
    assert stats["invalid"] == np.count_nonzero(~(a & b))


def test_K18_03_K01_03_mask_memory_is_local_to_source_block(monkeypatch):
    f, valid = pattern()
    # Source tiles contain 32 x 48 pixels. Mask tiles contain 16 x 32 flags.
    needed = 32 * 48 + 16 * 32
    assert valid.size > needed
    monkeypatch.setattr("sa_data.memory.available", lambda: needed)
    check = execute("data.check", {}, [f])
    assert not check.error and check.result["bands"]["layers"][0]["stats"]["valid"] == valid.sum()
    monkeypatch.setattr("sa_data.memory.available", lambda: needed - 1)
    assert execute("data.check", {}, [f]).error == "raster_memory"


def test_K18_03_RS_F02_missing_last_mask_tile_does_not_fill_with_zeros():
    f, _ = pattern()
    raw = base64.b64decode(f.content)
    with tif.TiffFile(io.BytesIO(raw)) as image:
        directory = image.pages[1]
        limit = directory.dataoffsets[-1] + directory.databytecounts[-1]
    damaged = f.model_copy(update={"content": base64.b64encode(raw[: limit - 1]).decode()})
    for name, params in (("data.check", {}), ("rs.ndvi", {"red_band": 1, "nir_band": 2})):
        result = execute(name, params, [damaged])
        assert result.error == "raster" and not result.result
