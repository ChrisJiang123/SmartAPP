"""A plane used in a different analysis can still be a demonstration input."""

import base64
import io
from zipfile import ZipFile

import numpy as np
import pytest
from sa_data import sample_raster
from sa_tools.registry import execute
from test_ndvi_example import four_layers


@pytest.mark.parametrize("role", ["before", "after"])
@pytest.mark.parametrize(
    "band,code,label",
    [(1, "blue", "蓝光"), (2, "green", "绿光"), (3, "red", "红光"), (4, "nir", "近红外")],
)
def test_K18_03_K01_04_change_records_original_band_only_for_matching_epoch(
    monkeypatch, role, band, code, label
):
    data = np.arange(1, 61, dtype=np.int16).reshape(4, 3, 5)
    data[:, 0, 1] = -9999
    reference = tuple(sample_raster.plane_digest(np.where(p == -9999, np.nan, p)) for p in data)
    monkeypatch.setattr(sample_raster, "INDEX", {(3, 5): reference})
    changed = data.copy()
    changed[band - 1, 0, 0] += 10
    original = four_layers(data)
    modified = four_layers(changed)
    original.name = "甲.tif"
    modified.name = "乙.tif"
    files = [original, modified] if role == "before" else [modified, original]
    result = execute("rs.change", {"band": band, "threshold": 5}, files)
    assert not result.error and result.result["sampleScenes"] == {role: code}
    assert result.result["stats"]["increase" if role == "before" else "decrease"] == 1
    assert result.result["demo"]
    with ZipFile(io.BytesIO(base64.b64decode(result.result["archive"]))) as z:
        text = z.read("sample.txt").decode("utf-8-sig")
        assert label in text and "植被指数示例" in text and text in result.notices


def test_K18_03_K01_04_single_channel_never_certifies_the_entire_scene(monkeypatch):
    a = np.arange(1, 61, dtype=np.int16).reshape(4, 3, 5)
    b = a.copy()
    b[0, 1, 1] += 5
    reference = tuple(sample_raster.plane_digest(p.astype(np.float64)) for p in a)
    monkeypatch.setattr(sample_raster, "INDEX", {(3, 5): reference})
    files = [four_layers(a), four_layers(b)]
    files[1].name = "乙.tif"
    result = execute("rs.change", {"band": 4, "threshold": 5}, files)
    assert result.result["sampleScenes"] == {"before": "nir", "after": "nir"}
    assert any("所选波段" in note for note in result.notices)
    assert "sampleScenes" not in execute("rs.ndvi", {}, [files[1]]).result
