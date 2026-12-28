"""Archive B validity tables reconciled against full-resolution pixels."""

import base64
import csv
import io
from zipfile import ZipFile

import numpy as np
import pytest
from sa_data.pixel_table import change_table, ndvi_table
from sa_spec.models import Issue
from sa_tools.registry import execute
from test_change import Q, pair
from test_ndvi import scene


def test_K18_03_RS_D04_six_classes_over_the_full_grid():
    red = [[1, 1, -99, 1], [0, 1, 1, 1]]
    nir = [[3, 5, 4, np.nan], [0, np.nextafter(-1.0, 0.0), -3, -99]]
    data = scene(red=red, nir=nir, mask=[[1, 0, 1, 1], [1, 1, 1, 1]])
    result = execute("rs.ndvi", {}, [data]).result
    table = result["validity"]
    assert table["total"] == 8 and table["nodata"] == 6
    assert [r["class"] for r in table["rows"]] == [
        "valid",
        "redInvalid",
        "nirInvalid",
        "bothInvalid",
        "zero",
        "unstable",
    ]
    assert [r["pixels"] for r in table["rows"]] == [2, 1, 2, 1, 1, 1]
    assert [r["grid_percent"] for r in table["rows"]] == [25, 12.5, 25, 12.5, 12.5, 12.5]
    assert sum(r["area_m2"] for r in table["rows"]) == 800
    red = np.ones((2, 1025))
    nir = red.copy()
    nir[:, 1::3] = -99
    res = execute("rs.ndvi", {}, [scene(red=red, nir=nir)]).result
    assert res["validity"]["total"] == 2050
    row = res["validity"]["rows"][2]
    assert row["pixels"] == int(np.count_nonzero(nir == -99)) and row["grid_percent"] == round(
        row["pixels"] * 100 / 2050, 4
    )


def test_K18_03_pair_validity_and_download_use_identical_rows():
    info = execute("rs.change", Q, pair()).result
    table = info["validity"]
    assert table["total"] == 8 and table["nodata"] == 3
    assert [row["pixels"] for row in table["rows"]] == [5, 1, 1, 1]
    assert [row["area_m2"] for row in table["rows"]] == [500, 100, 100, 100]
    with ZipFile(io.BytesIO(base64.b64decode(info["archive"]))) as files:
        rows = list(csv.DictReader(io.StringIO(files.read("validity.csv").decode())))
    assert rows == [{k: str(v) for k, v in row.items()} for row in table["rows"]]
    assert [float(row["grid_percent"]) for row in rows] == [62.5, 12.5, 12.5, 12.5]


@pytest.mark.parametrize(
    "change",
    [
        {"valid": 1},
        {"redInvalid": True},
        {"nirInvalid": 0.0},
        {"zero": -1},
        {"total": 4.0},
        {"valid": 0, "zero": 4},
    ],
)
def test_K18_03_malformed_ndvi_partition(change):
    stats = execute("rs.ndvi", {}, [scene()]).result["stats"]
    with pytest.raises(Issue):
        ndvi_table(stats | change, 4, 100.0)


@pytest.mark.parametrize(
    "change",
    [
        {"valid": 6},
        {"stable": -1},
        {"bothInvalid": True},
        {"invalid": 2},
        {"changed": 0},
        {"increase": 1.0},
        {"pixelArea": float("nan")},
        {"area": 30.0},
    ],
)
def test_K18_03_malformed_pair_partition(change):
    stats = execute("rs.change", Q, pair()).result["stats"]
    with pytest.raises(Issue):
        change_table(stats | change, 8)
