"""Archive B rounds the three valid class counts as NumPy integers and invalid as Python int."""

import base64
import csv
import io
import math
from zipfile import ZipFile

import pytest
import tifffile
from sa_tools.registry import execute
from test_change import Q, pair


def fine_cells(area):
    files = pair()
    for f in files:
        raw = io.BytesIO(base64.b64decode(f.content))
        with tifffile.TiffFile(raw, mode="r+") as ds:
            ds.pages[0].tags[33550].overwrite((1.0, area, 0.0))
        f.content = base64.b64encode(raw.getvalue()).decode()
    return files


@pytest.mark.parametrize(
    "area,expected",
    [
        (1.5e-6, [4e-6, 2e-6, 2e-6, 5e-6]),
        (2.5e-6, [8e-6, 2e-6, 2e-6, 8e-6]),
        (3.5e-6, [1e-5, 4e-6, 4e-6, 1e-5]),
        (math.nextafter(2.5e-6, 0), [7e-6, 2e-6, 2e-6, 7e-6]),
        (math.nextafter(2.5e-6, 1), [8e-6, 3e-6, 3e-6, 8e-6]),
    ],
)
def test_K18_03_RS_D04_pixels_preserve_class_specific_six_place_rounding(area, expected):
    output = execute("rs.change", Q, fine_cells(area))
    assert not output.error
    data = output.result
    assert data["stats"]["area"] == 2 * area
    assert any("分类表" in note for note in output.losses) == (area in (1.5e-6, 2.5e-6, 3.5e-6))
    with ZipFile(io.BytesIO(base64.b64decode(data["archive"]))) as z:
        rows = list(csv.DictReader(io.StringIO(z.read("pixels.csv").decode())))
        validity = list(csv.DictReader(io.StringIO(z.read("validity.csv").decode())))
    assert [int(row["pixels"]) for row in rows] == [3, 1, 1, 3]
    assert [float(row["area_m2"]) for row in rows] == expected
    assert [float(row["area_m2"]) for row in validity] == [round(n * area, 6) for n in (5, 1, 1, 1)]


def test_K01_05_K18_03_readback_catches_a_one_digit_class_error(monkeypatch):
    write = ZipFile.writestr
    touched = []

    def incorrect(self, name, data, *args, **kwargs):
        if getattr(name, "filename", None) == "pixels.csv":
            assert "increase,1,2e-06" in data
            data = data.replace("increase,1,2e-06", "increase,1,3e-06")
            touched.append(True)
        return write(self, name, data, *args, **kwargs)

    monkeypatch.setattr(ZipFile, "writestr", incorrect)
    report = execute("rs.change", Q, fine_cells(2.5e-6))
    assert touched == [True] and report.error == "integrity" and not report.result
