"""Check both signs of the calibration and the two floats adjacent to a threshold."""

import base64
import io
import math
from zipfile import ZipFile

import numpy as np
import pytest
import tifffile as tif
from sa_spec.models import File
from sa_tools.registry import execute


def scene(values, scale, name, hidden=()):
    stream = io.BytesIO()
    metadata = (
        "<GDALMetadata>"
        f'<Item name="SCALE" sample="1" role="scale">{scale}</Item>'
        '<Item name="OFFSET" sample="1" role="offset">12</Item>'
        '<Item name="UNITTYPE" sample="1" role="unittype">K</Item></GDALMetadata>'
    )
    values = np.asarray(values, dtype=np.float64)
    data = np.stack([np.full_like(values, -99), values], axis=-1)
    mask = np.ones(values.shape, dtype=bool)
    for loc in hidden:
        mask[loc] = False
    tags = [
        (33550, "d", 3, (2.5, 1.5, 0), False),
        (33922, "d", 6, (0, 0, 0, 500000, 3321000, 0), False),
        (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
        (42112, "s", 0, metadata, False),
        (42113, "s", 0, "-99", False),
    ]
    with tif.TiffWriter(stream) as writer:
        writer.write(
            data,
            metadata=None,
            compression="deflate",
            tile=(128, 128),
            extratags=tags,
            planarconfig="contig",
            photometric="minisblack",
        )
        writer.write(
            mask,
            metadata=None,
            compression="deflate",
            tile=(128, 128),
            photometric="mask",
            subfiletype=4,
        )
    return File(name=name + ".tif", content=base64.b64encode(stream.getvalue()).decode())


def neighbors(scale):
    lower = math.nextafter(2, 0)
    upper = math.nextafter(2, math.inf)
    steps = np.array([[lower, 2, upper, -lower, -2, -upper, 0]])
    return [scene(np.zeros_like(steps), scale, "前期"), scene(steps, scale, "后期")], steps


def grids(result):
    with ZipFile(io.BytesIO(base64.b64decode(result["archive"]))) as bundle:
        return tuple(
            tif.imread(io.BytesIO(bundle.read(name))) for name in ("change.tif", "difference.tif")
        )


@pytest.mark.parametrize("scale", [0.5, -0.5])
@pytest.mark.parametrize("reverse", [True, False])
def test_K18_03_two_adjacent_floats_and_direction(scale, reverse):
    files, values = neighbors(scale)
    if reverse:
        files.reverse()
    outcome = execute("rs.change", {"band": 2, "threshold": 1}, files)
    assert not outcome.error
    stats = outcome.result["stats"]
    assert stats["changed"] == 4 and stats["area"] == 15 and stats["valid"] == 7
    codes, delta = grids(outcome.result)
    positive = (scale > 0) != reverse
    assert codes.tolist() == [[0, 1, 1, 0, 2, 2, 0] if positive else [0, 2, 2, 0, 1, 1, 0]]
    assert np.array_equal(delta, values / (2 if positive else -2))


@pytest.mark.parametrize("threshold", [0, -1, True, math.inf, math.nan])
def test_K18_03_unusable_threshold_blocks_output(threshold):
    reply = execute("rs.change", {"band": 2, "threshold": threshold}, neighbors(0.5)[0])
    assert reply.error and not reply.result


def test_K18_03_overflow_only_in_visible_cells():
    end = np.finfo(np.float64).max
    second = scene([[-end, 22]], 0.5, "后期")
    for masked in (True, False):
        first = scene([[end, 20]], 0.5, "前期", [(0, 0)] if masked else [])
        reply = execute("rs.change", {"band": 2, "threshold": 1}, [first, second])
        if masked:
            assert not reply.error
            classes, delta = grids(reply.result)
            assert classes.tolist() == [[255, 1]]
            assert np.isnan(delta[0, 0]) and delta[0, 1] == 1
        else:
            assert reply.error == "pair_overflow" and not reply.result
