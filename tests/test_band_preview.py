"""Band thumbnails are display-only. They neither select a band nor replace full statistics."""

import base64

import numpy as np
import pytest
from sa_agent.work import Service
from sa_data.band_preview import BandPreview
from sa_tools.project import Project
from sa_tools.registry import execute
from test_bands import image
from test_lineage import run
from test_ndvi import scene


def read(layer):
    data = layer["preview"]
    return np.frombuffer(base64.b64decode(data["pixels"], validate=True), dtype="uint8").reshape(
        data["height"], data["width"]
    )


@pytest.mark.parametrize("planar", ["separate", "contig"])
@pytest.mark.parametrize("tile", [True, False])
def test_RS_F02_preview_tiling_sentinels_and_nulls(planar, tile):
    doc = image([None] * 4, planar=planar, tile=tile, missing=True)
    result = execute("rs.bands", {}, [doc]).result
    assert result["canChoose"] and not result["selected"]
    first, second, _, empty = result["layers"]
    a = read(first)
    assert a.shape == (18, 17) and (a == 0).sum() == 2
    assert a[0, 0] == 1 and a[0, 1] == a[0, 2] == 0 and a[-1, -1] == 255
    assert first["stats"]["valid"] == 304 and second["stats"]["valid"] == 306
    assert (read(second) != 0).all() and not read(empty).any()


def test_RS_F02_preview_samples_original_grid_across_tiles():
    values = np.arange(151 * 239, dtype="float64").reshape(151, 239)
    thumb = BandPreview(239, 151, 2)
    for y in range(0, 151, 16):
        for x in range(0, 239, 32):
            thumb.add(0, y, x, values[y : y + 16, x : x + 32])
    pixels = read({"preview": thumb.render(0, {"min": 0.0, "max": float(values.max())})})
    h, w = pixels.shape
    assert w == 80 and h == 51
    expected = values[
        np.ix_(
            ((np.arange(h) + 0.5) * 151 / h).astype(int), ((np.arange(w) + 0.5) * 239 / w).astype(int)
        )
    ]
    np.testing.assert_array_equal(pixels, 1 + np.rint(expected / values.max() * 254))


def test_RS_F02_preview_is_not_a_band_selection(tmp_path):
    app = Service(Project(tmp_path / "波段.smartapp"))
    key = app.db.create()
    item = scene(labels=("", ""), red=[[0, 0], [0, 0]])
    state = run(app, key, "算一下这张影像的植被指数，出张图", [item])
    reply = state["entries"][-1]["bands"]
    assert state["pending"] and not state["current"] and not reply["selected"]
    assert (read(reply["layers"][1]) == 128).all()
    selected = execute("rs.bands", {}, [scene()]).result
    assert selected["selected"] and all("preview" not in layer for layer in selected["layers"])
