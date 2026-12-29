"""Keep archive reads separate from the product's header and geometry checks."""

import hashlib

import pytest
import replay_pair
from sa_tools.registry import execute
from test_grid_metadata import thermal


def test_K18_03_source_integrity_for_all_pair_functions(monkeypatch):
    keys = set(replay_pair.HASHES)
    assert keys == {"smartgis/pair_grid.py", "smartgis/geotiff.py", "tests/test_grid_metadata.py"}
    items = {k: k.encode() for k in keys}
    monkeypatch.setattr(
        replay_pair, "HASHES", {k: hashlib.sha256(v).hexdigest() for k, v in items.items()}
    )
    for bad in items:
        with pytest.raises(ValueError, match="摘要"):
            replay_pair.prepare(
                lambda name, changed=bad: items[name] + (b"!" if changed == name else b"")
            )


def test_K18_03_compare_only_public_header_data_and_presence_of_labels():
    files = [thermal(90), thermal(110)]
    data = execute("rs.check_pair", {"band": 2}, files).result
    assert replay_pair.common(data) == {
        "epsg": 4547,
        "width": 3,
        "height": 2,
        "bounds": [500000, 3320996, 500012, 3321000],
        "resolution": [4, 2],
        "pixel_area_m2": 8,
        "band": 2,
        "unit": "K",
        "scale": 0.5,
        "offset": 3,
    }
    assert data["bandMetadata"]["descriptionMatch"] is True
    assert "S2" not in str(data["bandMetadata"])
