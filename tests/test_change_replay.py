"""Validate the archive adapter against the current two-date calculation."""

import base64
import hashlib

import numpy as np
import pytest
import replay_change as changes
from sa_data.pixel_table import change_partition
from sa_spec.models import Issue
from test_change import Q, pair


def test_K18_03_two_date_adapter_authenticates_both_archived_inputs(monkeypatch):
    items = {name: name.encode() for name in changes.HASHES}
    assert set(items) == {"tests/test_change_contract.py", "smartgis/raster.py"}
    monkeypatch.setattr(changes, "HASHES", {k: hashlib.sha256(v).hexdigest() for k, v in items.items()})
    for changed in items:
        with pytest.raises(ValueError, match="摘要"):
            changes.prepare(lambda name, bad=changed: items[name] + (b"?" if name == bad else b""))


def test_K18_03_two_date_adapter_exports_and_order():
    files = dict(zip(("before", "after"), [base64.b64decode(f.content) for f in pair()], strict=True))
    result, files = changes.analyze(files, Q)
    assert [row[1] for row in result["rows"]] == [3, 1, 1, 3]
    assert result["statistics"]["area_m2"] == 200
    assert result["statistics"]["nodata"] == 3
    assert result["metrics"] == [
        ["变化面积", 200, "m²"],
        ["有效区变化率", 40, "%"],
        ["有效覆盖率", 62.5, "%"],
    ]
    assert {"change.tif", "difference.tif", "validity.csv", "pixels.csv"} == set(files)


@pytest.mark.parametrize(
    "partition,valid", [([1, -1, 2, 0], 1), ([1, 0, 1, 0], 2), ([1, 1, 0], 1), ([1, 1, 0, 0, 0], 1)]
)
def test_K18_03_RS_F16_full_grid_validity_rejects_unaccounted_pixels(partition, valid):
    with pytest.raises(Issue, match="pixel_table"):
        change_partition(partition, 2, valid, 100)
    with pytest.raises(changes.Problem, match="有效性分区"):
        changes.validity(np.array(partition), 2, valid, 100)


def test_K18_03_RS_F16_valid_four_classes_and_pixel_areas():
    records = changes.validity(np.array([1, 2, 3, 4]), 10, 1, 3.75)["classes"]
    assert [row["pixels"] for row in records] == [1, 2, 3, 4]
    assert [row["area_m2"] for row in records] == [3.75, 7.5, 11.25, 15]
