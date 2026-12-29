"""Read the actual PNG bytes and verify nearest-centre sampling independently of the exporter."""

import base64
import io
import struct
import zlib
from zipfile import ZipFile

import numpy as np
import pytest
import tifffile as tif
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import Q, single
from test_lineage import run
from test_ndvi import scene


def pixels(url):
    raw = base64.b64decode(url.split(",")[1], validate=True)
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack_from(">II", raw, 16)
    offset = raw.index(b"IDAT") + 4
    length = struct.unpack_from(">I", raw, offset - 8)[0]
    scan = np.frombuffer(zlib.decompress(raw[offset : offset + length]), dtype="uint8").reshape(h, -1)
    assert not scan[:, 0].any()
    return scan[:, 1:].reshape(h, w, 4)


@pytest.mark.parametrize("shape", [(7, 1025), (1537, 8), (1024, 9), (1, 2048)])
def test_K18_03_RS_D04_whole_grid_centres_and_transparency(shape):
    h, w = shape
    y, x = np.indices(shape)
    pattern = (x + 2 * y) % 4
    red = np.ones(shape)
    nir = np.array([1, 3, 0, -99])[pattern]
    ndvi = execute("rs.ndvi", {}, [scene(red=red, nir=nir)])
    images = [single(np.full(shape, 10, dtype="uint8")), single(np.array([10, 20, 0, 255])[pattern])]
    change = execute("rs.change", Q, images)
    ratio = min(1, 1024 / max(h, w))
    ph, pw = max(1, round(h * ratio)), max(1, round(w * ratio))
    expected = pattern[
        np.ix_(
            [int((i + 0.5) * h / ph) for i in range(ph)], [int((i + 0.5) * w / pw) for i in range(pw)]
        )
    ]
    for reply, colors in (
        (ndvi, [[245, 231, 187], [130, 183, 109], [36, 101, 157]]),
        (change, [[192, 201, 202], [208, 99, 40], [36, 110, 167]]),
    ):
        assert not reply.error
        grid = pixels(reply.result["preview"])
        assert grid.shape == (ph, pw, 4)
        assert np.array_equal(grid[:, :, 3], (expected != 3) * 255)
        for code, color in enumerate(colors):
            assert (grid[expected == code, :3] == color).all()
        assert reply.result["stats"]["valid"] == np.count_nonzero(pattern != 3)
        if ratio < 1:
            assert reply.result["previewGrid"] == {"width": pw, "height": ph, "method": "nearest"}
            assert any(f"{pw} × {ph}" in line and "抽样" in line for line in reply.losses)
        else:
            assert "previewGrid" not in reply.result
    with ZipFile(io.BytesIO(base64.b64decode(change.result["archive"]))) as bundle:
        full = tif.imread(io.BytesIO(bundle.read("change.tif")))
        np.testing.assert_array_equal(full, np.array([0, 1, 2, 255])[pattern])
    full_index = tif.imread(io.BytesIO(base64.b64decode(ndvi.result["geotiff"])))
    np.testing.assert_array_equal(full_index, np.array([0, 0.5, -1, np.nan])[pattern])


@pytest.mark.parametrize("empty", [True, False])
def test_K18_03_K01_05_unsampled_change_is_disclosed_after_reopen(tmp_path, empty):
    cells = np.full((1, 2048), 10, dtype="uint8")
    other = cells.copy()
    other[0, 0] = 20
    if empty:
        other[0, 1::2] = 255
    files = [single(cells), single(other, name="后期.tif")]
    path = tmp_path / "预览.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    saved = run(app, key, "比较两期影像，第1波段，阈值5", files)
    result = saved["current"]
    assert result["count"] == 1 and result["stats"]["increase"] == 1
    notice = "没有抽到有效像元" if empty else "没有抽到变化像元"
    assert notice in str(result["losses"]) and notice in str(saved["entries"][-1]["notices"])
    assert Service(Project(path)).db.read(key)["current"] == result
