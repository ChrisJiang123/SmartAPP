"""Archive B test_zonal_contract.py, with the same 2 m by 3 m grid and assignments."""

import base64
import csv
import io
import itertools
import json
from zipfile import ZipFile

import numpy as np
import pytest
import tifffile as tif
from sa_data.ndvi import Grid
from sa_data.zonal import FIELDS, Zonal, balance_rows
from sa_spec.models import Issue
from sa_tools.registry import execute
from test_change import single
from test_zonal import PARAMS, parcels


def regions():
    layer = parcels([(0, -6, 3, 0), (3, -6, 6, 0), (6, -6, 8, 0), (8, -6, 8.25, 0)])
    raw = json.loads(layer.content)
    by_id = {"0": "10", "1": "2", "2": "x", "3": "z"}
    for feature in raw["features"]:
        feature["id"] = by_id[feature["id"]]
    raw["features"].sort(key=lambda f: ["2", "10", "x", "z"].index(f["id"]))
    return layer.model_copy(update={"content": json.dumps(raw)})


def group():
    return Zonal(regions(), 4547, Grid(4547, [500000, 3320994, 500012, 3321000], 2, 3), 6, 2)


def inputs():
    labels = np.array([[1, 2, 0, 255, 255, 0], [2, 255, 0, 255, 1, 255]], dtype=np.uint8)
    flags = np.array([[0, 0, 0, 1, 2, 0], [0, 3, 0, 2, 0, 3]], dtype=np.uint8)
    return labels, flags


def check(summary, ledger):
    assert summary["shared"] == 2
    a, b, c, d = summary["rows"]
    assert [r["id"] for r in summary["rows"]] == ["10", "2", "x", "z"]
    assert (a["pixels"], a["increase"], a["decrease"], a["bothInvalid"]) == (4, 1, 2, 1)
    assert a["shared"] == 2 and a["area"] == 18.0
    assert a["validPercent"] == 75.0 and a["changedPercent"] == 100.0
    assert b["stable"] == 2 and b["area"] == 0.0
    assert c["beforeInvalid"] == c["afterInvalid"] == 1
    assert c["status"] == "no_valid" and d["status"] == "no_center"
    assert c["area"] is None and d["area"] is None
    assert c["validPercent"] == 0.0 and d["validPercent"] is None
    assert summary["outside"]["pixels"] == 4 and summary["outside"]["area"] == 6.0
    assert summary["inside"]["changedPercent"] == 60.0
    rows = list(csv.DictReader(io.StringIO(ledger.decode("utf-8-sig"))))
    assert [r["changed_area_m2"] for r in rows] == ["18.0", "0.0", "", "", "6.0"]
    assert [r["zone_type"] for r in rows] == ["parcel"] * 4 + ["outside"]
    assert rows[-1]["parcel_id"] == rows[-1]["grid_extent"] == ""


@pytest.mark.parametrize("order", list(itertools.permutations([(0, 1), (1, 5), (5, 6)])))
def test_K18_03_preserve_six_classes_in_every_order(order):
    z = group()
    labels, flags = inputs()
    for start, end in order:
        z.add(start, 0, labels[:, start:end], flags[:, start:end])
    stats = dict(zip(FIELDS, [3, 2, 2, 1, 2, 2], strict=True))
    summary = z.finish(stats | {"pixelArea": 6.0, "valid": 7, "changed": 4, "invalid": 5})
    check(summary, balance_rows(summary))


def images():
    labels, flags = inputs()
    first = np.where(flags & 1, 255, 20)
    second = np.where(flags & 2, 255, np.select([labels == 1, labels == 2], [25, 15], 20))

    def scene(data, name):
        img = single(data.astype("uint8"), name=name)
        buffer = io.BytesIO(base64.b64decode(img.content))
        with tif.TiffFile(buffer, mode="r+") as dataset:
            dataset.pages[0].tags[33550].overwrite((2.0, 3.0, 0.0))
        return img.model_copy(update={"content": base64.b64encode(buffer.getvalue()).decode()})

    return [scene(first, "前期.tif"), scene(second, "后期.tif"), regions()]


def test_K18_03_K01_03_six_classes_through_geotiff_and_zip():
    result = execute("rs.zonal", PARAMS, images())
    assert not result.error
    with ZipFile(io.BytesIO(base64.b64decode(result.result["archive"]))) as archive:
        check(result.result["zonal"], archive.read("zonal_balance.csv"))


def stable(n):
    return dict.fromkeys(FIELDS, 0) | {
        "pixelArea": 6.0,
        "stable": n,
        "valid": n,
        "changed": 0,
        "invalid": 0,
    }


def add_blank(z, x, y, w, h):
    data = np.zeros((h, w), dtype=np.uint8)
    z.add(x, y, data, data)


@pytest.mark.parametrize("bad", [(0, 0, 3, 2), (2, 0, 3, 2), (1, 1, 1, 1), (0, 0, 6, 2)])
def test_K18_03_retry_after_overlapping_tile(bad):
    z = group()
    add_blank(z, 0, 0, 3, 2)
    with pytest.raises(Issue, match="zonal_window"):
        add_blank(z, *bad)
    add_blank(z, 3, 0, 3, 2)
    summary = z.finish(stable(12))
    assert summary["inside"]["pixels"] == 8 and summary["outside"]["pixels"] == 4


@pytest.mark.parametrize(
    "bad",
    [
        (-1, 0, 1, 1),
        (5, 1, 2, 1),
        (3, -1, 1, 1),
        (2, 2, 1, 1),
        (0.25, 0, 1, 1),
        (0, 0.5, 1, 1),
        (1, 0, 0, 1),
        (0, 0, 1, 0),
    ],
)
def test_K18_03_invalid_window_keeps_counts_unchanged(bad):
    z = group()
    with pytest.raises(Issue, match="zonal_window"):
        add_blank(z, *bad)
    assert not z.counts.any() and not z.shared.any() and not z.centres.any()
    assert z.covered == 0 and not z.windows


def test_K18_03_retry_after_missing_column():
    z = group()
    add_blank(z, 0, 0, 5, 2)
    with pytest.raises(Issue, match="zonal_incomplete"):
        z.finish(stable(10))
    add_blank(z, 5, 0, 1, 2)
    assert z.finish(stable(12))["outside"]["pixels"] == 4
