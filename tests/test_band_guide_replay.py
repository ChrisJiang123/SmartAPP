"""Exercise both paths through the archived guide adapter without Rasterio."""

import base64
import hashlib

import pytest
import replay_band_guide as guide
from test_bands import image
from test_ndvi import scene


def test_RS_F02_K18_03_reject_a_modified_guide_before_collecting_any_tests(monkeypatch):
    raw = b"untrusted text"
    assert guide.PATH == "tests/test_band_guide.py"
    monkeypatch.setattr(guide, "DIGEST", hashlib.sha256(raw).hexdigest())
    with pytest.raises(ValueError, match="摘要"):
        guide.prepare(raw + b"?")


def test_RS_F02_K18_03_preserve_layer_order_and_the_actual_file_hash():
    f = scene(labels=("B08 NIR", "B04 Red"))
    result = guide.guide_ndvi(guide.BandGuide(file=f.content, named_pair=True))
    assert result["suggested"] == {"red_band": 2, "nir_band": 1}
    assert result["sha256"] == hashlib.sha256(base64.b64decode(f.content)).hexdigest()
    assert all(r["stats"] is None for r in result["bands"])


def test_RS_F02_K18_03_use_current_statistics_and_refuse_an_unreadable_image():
    f = image([None, None], tile=True, missing=True)
    unknown = guide.guide(base64.b64decode(f.content))
    assert unknown["reason"] and not unknown["suggested"]
    assert [b["stats"]["valid"] for b in unknown["bands"]] == [304, 0]
    with pytest.raises(guide.Problem):
        guide.guide(b"invalid")
