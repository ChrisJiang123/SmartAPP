"""An archived test may see only actual measurements and independently verified inputs."""

import base64
import hashlib
import io

import pytest
import replay_index as index
import tifffile
from test_ndvi import scene


def test_RS_F16_reject_changes_to_either_pinned_source_before_collecting(monkeypatch):
    items = {name: name.encode() for name in index.HASHES}
    assert set(items) == {"tests/test_ndvi.py", "tests/test_ndvi_contract.py"}
    monkeypatch.setattr(index, "HASHES", {k: hashlib.sha256(v).hexdigest() for k, v in items.items()})
    for changed in items:
        with pytest.raises(ValueError, match="摘要"):
            index.prepare(lambda name, bad=changed: items[name] + (b"?" if name == bad else b""))


def test_RS_F16_adapter_exposes_exported_pixels_and_measured_validity():
    raw = base64.b64decode(scene(mask=[[False, True], [True, True]]).content)
    stats, data = index.calculate(raw, red_band=2, nir_band=1)
    assert stats["valid"] == 3 and stats["nodata"] == stats["invalid"]["both"] == 1
    assert stats["mean"] == 0 and stats["pixel_area"] == 100
    assert stats["red"]["band"] == 2 and stats["nir"]["band"] == 1
    with tifffile.TiffFile(io.BytesIO(data)) as tif:
        assert stats["method"] in tif.pages[0].tags[42112].value
        assert tif.asarray()[1].tolist() == [-0.5, 0.5]


def test_RS_F16_archive_failure_requires_an_actual_error():
    raw = base64.b64decode(scene().content)
    with pytest.raises(index.Problem, match="波段"):
        index.analyze({"image": raw}, {"red_band": 2, "nir_band": 2})
