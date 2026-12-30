"""Positions count from the top left of the full raster, including missing cells."""

import hashlib
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import pytest
import tifffile as tif
from sa_agent.work import Service
from sa_data import pair_review
from sa_tools.project import Project
from sa_tools.registry import execute
from test_integer_difference import QUERY, scene
from test_lineage import run
from test_raster_nodata import raster

SAY = "比较两期影像，第 1 波段，阈值 1"


def crossing(n, dtype, name):
    image = np.full((259, 263, 2), 3, dtype=dtype)
    image[256, 256:260, 1] = 0
    image[258, 260, 1] = n
    image[1, 1, 0] = 3 if n == 1 else 5
    return raster("0", name=name, values=image, dtype=dtype)


@pytest.mark.parametrize("reverse", [False, True])
def test_K18_03_RS_D04_K07_03_cross_tile_location_counts_invalid_and_unselected_cells(reverse):
    files = [crossing(1, "int16", "a.tif"), crossing(2**56, "uint64", "b.tif")]
    if reverse:
        files.reverse()
    first = execute("rs.change", QUERY, files)
    assert not first.error and first.result["stats"]["changed"] == 1
    second = execute("rs.change", QUERY | {"band": 2}, files)
    assert second.error == "raster" and not second.result
    notice = second.notices[0]
    assert all(s in notice for s in ("第 2 层", "左上", "第 259 行", "第 261 列", "精度"))
    assert str(2**56) not in notice


def test_K07_03_K18_03_RS_D04_difference_warning_keeps_map_and_redownload(tmp_path):
    path = tmp_path / "整数差值.smartapp"
    app = Service(Project(path))
    chat = app.db.create()
    old = run(app, chat, SAY, scene(0, 2**56))["current"]
    assert old["stats"]["increase"] == 1
    stale = run(app, chat, SAY, scene(1, 2**56))
    assert stale["current"] == old and not stale["pending"]
    entry = stale["entries"][-1]
    assert entry["retainedVersion"] == 1
    assert all(s in entry["answer"] for s in ("第 1 行", "第 1 列", "差值", "精度"))
    assert "100 平方米" not in entry["answer"]
    app = Service(Project(path))
    new = run(app, chat, SAY, scene(2**56, 0))["current"]
    assert new["version"] == 2 and new["stats"]["decrease"] == 1
    for item, expected in ((old, 1), (new, -1)):
        data = app.db.raster(chat, item["version"], archive=True)
        assert hashlib.sha256(data).hexdigest() == item["rasterId"]
        with ZipFile(BytesIO(data)) as bundle:
            cells = tif.imread(BytesIO(bundle.read("difference.tif")))
            np.testing.assert_equal(cells, [[expected, 0], [0, 0]])
    assert run(app, chat, "撤回")["current"] == old
    assert run(app, chat, "重做")["current"] == new


def test_K18_03_RS_D04_subtraction_matches_integer_arithmetic_across_both_signed_limits():
    values = [0, 1, -1, 3, -3, 2**64 - 2048, -(2**63)]
    for exponent in range(52, 64):
        for offset in (-16, -1, 0, 1, 16):
            n = 2**exponent + offset
            if int(float(n)) == n:
                values.append(n)
                if n <= 2**63:
                    values.append(-n)
    pairs = [(a, b) for a in values for b in values]
    left, right = np.asarray(pairs, dtype=np.float64).T
    positions = np.array([int(float(b - a)) != b - a for a, b in pairs])
    assert np.any(positions) and not np.all(positions)
    np.testing.assert_equal(pair_review.lost_differences(left, right, right - left), positions)
