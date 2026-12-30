"""Only convert bands used by the calculation, while still decoding the entire input."""

from unittest.mock import patch

import numpy as np
import pytest
from sa_data import bands, change, ndvi
from sa_spec.models import Issue
from sa_tools.registry import execute
from test_bands import image
from test_change import Q
from test_ndvi import scene
from test_raster_preview_grid import pixels


@pytest.mark.parametrize("storage", ["separate", "contig"])
@pytest.mark.parametrize("tile", [False, True])
def test_RS_D04_K18_03_window_filter_preserves_masks_edges_and_full_inspection(storage, tile):
    file = image([None] * 7, planar=storage, tile=tile, missing=True)
    with bands.open_scene([file]) as (_, page, mask):
        chosen = list(bands.samples(page, mask, bands=(7, 1)))
        complete = list(bands.samples(page, mask))
        expected = [v for v in complete if v[0] in (0, 6)]
        assert len(chosen) == len(expected) == 8 and len(complete) == 28
        for got, full in zip(chosen, expected, strict=True):
            assert got[:3] == full[:3]
            np.testing.assert_equal(got[3], full[3])
        assert np.isnan(chosen[0][3][0, 1:3]).all()
        assert all(np.isnan(a).all() for i, _, _, a in chosen if i == 6)
        assert len(bands.statistics(page, mask)) == 7


def test_RS_D04_K18_03_do_not_skip_unselected_damaged_segment(monkeypatch):
    with bands.open_scene([image([None] * 2)]) as (_, page, mask):
        original = page.segments

        def missing(**opts):
            for data, position, shape in original(**opts):
                yield (None if position[0] == 1 else data), position, shape

        monkeypatch.setattr(page, "segments", missing)
        with pytest.raises(Issue, match="raster"):
            list(bands.samples(page, mask, bands=(1,)))


def test_RS_D04_K18_03_pass_actual_selected_channels_and_apply_visibility():
    files = [scene(), scene(nir=[[13, 2], [1, 12]], mask=[[1, 0], [1, 1]])]
    with patch.object(change, "samples", wraps=bands.samples) as read:
        reply = execute("rs.change", Q, files)
        assert not reply.error and reply.result["stats"]["increase"] == 1
        assert [c.kwargs.get("bands") for c in read.call_args_list] == [(1,), (1,)]
    with patch.object(ndvi, "samples", wraps=bands.samples) as read:
        out = execute("rs.ndvi", {}, files[1:])
        assert not out.error and out.result["stats"]["valid"] == 3
        assert read.call_args.kwargs.get("bands") == (2, 1)
        assert pixels(out.result["preview"])[0, 1, 3] == 0


def test_RS_D04_one_display_copy_for_three_colors_and_read_only_source():
    values = np.array([[0.0, np.nan, -1.0], [0.5, 1.0, -0.5]])[:, ::-1]
    old = values.copy()
    values.setflags(write=False)
    with patch.object(np, "nan_to_num", wraps=np.nan_to_num) as convert:
        rgba = pixels(ndvi.preview(values))
        assert convert.call_count == 1
    np.testing.assert_equal(old, values)
    np.testing.assert_equal(
        rgba,
        [
            [[36, 101, 157, 255], [245, 231, 187, 0], [245, 231, 187, 255]],
            [[174, 204, 215, 255], [15, 99, 73, 255], [130, 183, 109, 255]],
        ],
    )
    np.testing.assert_equal(pixels(ndvi.png_preview(rgba[:, ::-1])), rgba[:, ::-1])
