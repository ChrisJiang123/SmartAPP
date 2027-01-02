"""Check the actual early floating-point layer, including padded edge tiles."""

from io import BytesIO

import numpy as np
import pytest
import tifffile as tif
from sa_data.ndvi_review import verify_saved_index
from sa_spec.models import Issue


def archive(values, *, block=256):
    stream = BytesIO()
    tif.imwrite(
        stream,
        np.array(values, dtype=np.float64),
        metadata=None,
        photometric="minisblack",
        compression="deflate",
        tile=(block, block),
        extratags=[(42113, "s", 0, "nan", False)],
    )
    stream.seek(0)
    return stream


def mixed():
    cells = np.full((257, 259), np.nan)
    cells[0, 0], cells[0, 258] = 2.0, 0.125
    cells[256, 0], cells[256, 258] = -2.0, 0.375
    stats = {"min": -2.0, "max": 2.0, "mean": 0.125, "valid": 4, "windows": 4, "outside": 2}
    return cells, stats


def test_K01_05_K07_06_K18_03_do_not_count_tile_padding_or_materialize_grid(monkeypatch):
    cells, stats = mixed()

    def no_full_read(*args, **kwargs):
        raise AssertionError("expected one tile at a time")

    monkeypatch.setattr(tif.TiffPage, "asarray", no_full_read)
    stream = archive(cells)
    verify_saved_index(stream, 259, 257, stats)
    assert not stream.closed


@pytest.mark.parametrize(
    ("field", "value"),
    [("min", -3), ("max", 3), ("mean", 0.5), ("valid", 5), ("outside", 1), ("windows", 3)],
)
def test_K01_05_K07_06_K18_03_same_range_is_not_evidence_of_the_mean(field, value):
    cells, stats = mixed()
    with pytest.raises(Issue, match="integrity"):
        verify_saved_index(archive(cells), 259, 257, {**stats, field: value})


@pytest.mark.parametrize("value", [-0.1, 0.1])
def test_K01_05_K07_06_K18_03_original_mean_rounding(value):
    grid = [[value, value, value]]
    stats = {"min": value, "max": value, "mean": value * 3 / 3, "valid": 3, "windows": 1, "outside": 0}
    assert stats["mean"] != value
    verify_saved_index(archive(grid), 3, 1, stats)
    with pytest.raises(Issue, match="integrity"):
        verify_saved_index(archive(grid), 3, 1, {**stats, "mean": value})


def test_K01_05_K07_06_K18_03_reject_infinite_truncated_and_wrong_grid():
    cells, stats = mixed()
    raw = archive(cells).getvalue()
    cells[1, 1] = np.inf
    for stream in (archive(cells), BytesIO(raw[:-3]), BytesIO(b"not a tiff"), archive(cells, block=128)):
        with pytest.raises(Issue, match="integrity"):
            verify_saved_index(stream, 259, 257, stats)
    with pytest.raises(Issue, match="integrity"):
        verify_saved_index(BytesIO(raw), 257, 259, stats)
