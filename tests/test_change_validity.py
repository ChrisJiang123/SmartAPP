"""Reproduce archive B raster validity grids through the registry and exports."""

import base64
import csv
import io
from zipfile import ZipFile

import numpy as np
import tifffile as tif
from sa_spec.models import File
from sa_tools.registry import execute
from test_change import single
from test_zonal import parcels

PARAMS = {"band": 2, "threshold": 20}


def masked(values, invalid, name):
    data = np.stack([np.full_like(values, -99), values], axis=-1)
    keep = np.ones(values.shape, dtype=bool)
    for pos in invalid:
        keep[pos] = False
    tags = [
        (33550, "d", 3, (2.5, 1.5, 0), False),
        (33922, "d", 6, (0, 0, 0, 500000, 3321000, 0), False),
        (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
        (42113, "s", 0, "-99", False),
    ]
    stream = io.BytesIO()
    options = {"tile": (128, 128), "metadata": None, "compression": "deflate"}
    with tif.TiffWriter(stream) as out:
        out.write(data, extratags=tags, photometric="minisblack", planarconfig="contig", **options)
        out.write(keep, subfiletype=4, photometric="mask", **options)
    return File(name=name + ".tif", content=base64.b64encode(stream.getvalue()).decode())


def edges():
    before = np.full((257, 513), 10, dtype="float32")
    after = before.copy()
    before[0, 0] = before[256, 512] = after[0, 256] = -99
    before[256, 0] = np.inf
    after[256, 256] = np.nan
    after[0, 2:4] = [30, -10]
    return [
        masked(before, [(255, 255), (0, 512)], "前期"),
        masked(after, [(0, 512), (256, 512)], "后期"),
    ]


def test_K18_03_last_row_and_column():
    result = execute("rs.change", PARAMS, edges()).result
    stats = result["stats"]
    total = 257 * 513
    valid = total - 7
    assert stats["valid"] == valid and stats["changed"] == 2 and stats["area"] == 7.5
    assert stats["windows"] == 6 and stats["invalid"] == 7
    with ZipFile(io.BytesIO(base64.b64decode(result["archive"]))) as z:

        def read(name):
            return list(csv.DictReader(io.StringIO(z.read(name).decode())))

        rows = read("validity.csv")
        counts = [valid, 3, 2, 2]
        assert [int(r["pixels"]) for r in rows] == counts
        assert [float(r["area_m2"]) for r in rows] == [n * 3.75 for n in counts]
        assert [float(r["grid_percent"]) for r in rows] == [round(100 * n / total, 6) for n in counts]
        assert [int(r["pixels"]) for r in read("pixels.csv")] == [valid - 2, 1, 1, 7]
        classes = np.zeros((257, 513), dtype="uint8")
        classes[0, 2:4] = [1, 2]
        for point in ((0, 0), (256, 0), (255, 255), (0, 256), (256, 256), (0, 512), (256, 512)):
            classes[point] = 255
        diff = np.zeros_like(classes, dtype="float64")
        diff[0, 2:4] = [20, -20]
        diff[classes == 255] = np.nan
        np.testing.assert_equal(tif.imread(io.BytesIO(z.read("change.tif"))), classes)
        np.testing.assert_equal(tif.imread(io.BytesIO(z.read("difference.tif"))), diff)


def test_K18_03_same_mask_for_parcels_and_grid():
    a = np.array([[10, -99, 10], [10, 10, 10]], dtype="float32")
    b = np.array([[30, 10, -99], [10, np.nan, 10]], dtype="float32")
    pair = [masked(a, [(1, 0), (1, 1)], "前期"), masked(b, [(1, 0)], "后期")]
    file = parcels([(0, -3, 7.5, 0)])
    result = execute("rs.zonal", PARAMS | {"source": 4547}, [*pair, file]).result
    row = result["zonal"]["rows"][0]
    assert [row[k] for k in ("valid", "beforeInvalid", "afterInvalid", "bothInvalid")] == [2, 1, 1, 2]
    assert row["changed"] == 1 and row["changedPercent"] == 50
    assert row["area"] == result["stats"]["area"] == 3.75


def test_K18_03_valid_mask_cannot_restore_missing_cells():
    a = np.ones((2, 3), dtype="int16")
    b = a.copy()
    a[0, 1] = -99
    files = [masked(a, [(0, 0)], "前期"), masked(b, [], "后期")]
    result = execute("rs.change", PARAMS, files).result
    assert result["stats"]["valid"] == 4 and result["count"] == 0
    line = np.ones((1, 2), dtype="int16")
    files = [masked(line, [(0, 1)], "前期"), masked(line, [(0, 0)], "后期")]
    assert execute("rs.change", PARAMS, files).error == "pair_empty"


def test_K18_03_common_validity_denominator():
    files = [
        single(np.array(x, dtype="uint8"))
        for x in ([[1, 255, 1], [1, 255, 1]], [[21, 1, 255], [1, 255, 1]])
    ]
    result = execute("rs.change", PARAMS | {"band": 1}, files).result
    assert [row["pixels"] for row in result["validity"]["rows"]] == [3, 1, 1, 1]
    assert result["stats"]["area"] == 100
    assert result["rates"] == {"changedPercent": 33.33, "validPercent": 50}


def test_K18_03_match_archived_percent_evaluation_order():
    a = np.ones((10, 16), dtype="uint8")
    b = a.copy()
    b.flat[:23] = 21
    q = PARAMS | {"band": 1}
    assert execute("rs.change", q, [single(a), single(b)]).result["rates"]["changedPercent"] == 14.37
    b.flat[23:] = 255
    assert execute("rs.change", q, [single(a), single(b)]).result["rates"]["validPercent"] == 14.37
