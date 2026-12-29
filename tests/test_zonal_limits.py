"""Replay large partitions and shared centre ownership from the archived zonal tests."""

import base64
import csv
import io
import json
from collections import Counter
from zipfile import ZipFile

import numpy as np
import tifffile as tif
from sa_spec.models import File
from sa_tools.registry import execute
from test_change import single
from test_zonal import parcels


def layer(bounds, dx, dy, width):
    doc = parcels([(l * dx, -b * dy, r * dx, -t * dy) for l, t, r, b in bounds])
    data = json.loads(doc.content)
    for f in data["features"]:
        f["id"] = "P" + f["id"].zfill(width)
    doc.content = json.dumps(data)
    return doc


def check(scene, zones):
    reply = execute("rs.zonal", {"threshold": 20, "band": 1, "source": 4547}, [*scene, zones])
    assert not reply.error
    z = reply.result["zonal"]
    assert z["outside"]["pixels"] == 0
    with ZipFile(io.BytesIO(base64.b64decode(reply.result["archive"]))) as archive:
        raw = archive.read("zonal_balance.csv")
        table = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
        classified = tif.imread(io.BytesIO(archive.read("change.tif")))
    assert len(table) == len(z["rows"]) + 1
    assert (
        table[-1]["zone_type"] == "outside"
        and table[-1]["coverage_status"] == table[-1]["changed_percent"] == ""
    )
    for row, export in zip(z["rows"], table[:-1], strict=True):
        assert export["parcel_id"] == row["id"]
        assert row["status"] == export["coverage_status"]
        assert (export["changed_area_m2"] == "") == (not row["valid"])
    return z, classified


def maximum():
    y, x = np.mgrid[:384, :512]
    before = ((x * 5 + y * 11) % 27 + 92).astype("uint8")
    after = before.copy()
    after[44:152, 75:230] += 35
    after[207:330, 271:436] -= 40
    after[(x - 395) ** 2 + (y - 96) ** 2 < 40**2] += 22
    before[175:200, :48] = 255
    after[:18, 230:] = 255
    bounds = [
        (512 * i // 50, 384 * j // 40, 512 * (i + 1) // 50, 384 * (j + 1) // 40)
        for j in range(40)
        for i in range(50)
    ]
    return [single(before), single(after, name="后期.tif")], layer(bounds, 10, 10, 4), bounds


def test_K18_03_maximum_parcels_match_independent_raster_slices():
    scene, regions, bounds = maximum()
    z, classified = check(scene, regions)
    assert z["shared"] == 0
    assert Counter(row["status"] for row in z["rows"]) == {"observed": 1969, "no_valid": 31}
    for i, (row, (l, t, r, b)) in enumerate(zip(z["rows"], bounds, strict=True)):
        assert row["id"] == f"P{i:04}"
        cells = classified[t:b, l:r]
        assert row["extent"] == "full" and row["gridPercent"] == 100
        assert row["gridArea"] == row["parcelArea"] == cells.size * 100
        assert row["validPercent"] == round(100 * np.count_nonzero(cells != 255) / cells.size, 6)
        assert row["status"] == ("observed" if np.any(cells != 255) else "no_valid")
        for label, key in [(0, "stable"), (1, "increase"), (2, "decrease"), (255, "nodata")]:
            assert row[key] == np.count_nonzero(cells == label)


def compare(labels, bounds):
    scenes = []
    for i, values in enumerate([[100, 100, 100, 255, 100, 255], [100, 120, 80, 130, 255, 255]]):
        raw = io.BytesIO()
        tif.imwrite(
            raw,
            np.array(values, dtype="uint8")[labels],
            metadata=None,
            photometric="minisblack",
            extratags=[
                (33550, "d", 3, (2.5, 1.5, 0.0), False),
                (33922, "d", 6, (0.0, 0.0, 0.0, 500000.0, 3321000.0, 0.0), False),
                (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
                (42113, "s", 0, "255", False),
            ],
        )
        scenes.append(File(name=f"{i}.tif", content=base64.b64encode(raw.getvalue()).decode()))
    return check(scenes, layer(bounds, 2.5, 1.5, 3))[0]


def test_K18_03_257_columns_at_tile_boundary():
    labels = np.arange(514).reshape(2, 257) % 6
    z = compare(labels, [(i, 0, i + 1, 2) for i in range(257)])
    assert len(z["rows"]) == 257
    for i, row in enumerate(z["rows"]):
        assert row["id"] == f"P{i:03}"
        expected = np.bincount(labels[:, i], minlength=6).tolist()
        keys = ["stable", "increase", "decrease", "beforeInvalid", "afterInvalid", "bothInvalid"]
        assert [row[k] for k in keys] == expected
        valid = sum(expected[:3])
        changed = sum(expected[1:3])
        assert (row["pixels"], row["valid"], row["nodata"]) == (2, valid, 2 - valid)
        assert row["changed"] == changed
        assert row["area"] == (3.75 * changed if valid else None)
        assert row["changedPercent"] == (round(100 * changed / valid, 6) if valid else None)


def test_K18_03_shared_corner_is_attributed_once():
    labels = np.array([[0, 0, 0], [0, 1, 0], [0, 0, 0]])
    z = compare(labels, [(0, 0, 1.5, 1.5), (1.5, 0, 3, 1.5), (0, 1.5, 1.5, 3), (1.5, 1.5, 3, 3)])
    assert [row["pixels"] for row in z["rows"]] == [4, 2, 2, 1]
    assert [row["shared"] for row in z["rows"]] == [3, 1, 1, 0]
    assert [row["changed"] for row in z["rows"]] == [1, 0, 0, 0]
    assert z["shared"] == 5
