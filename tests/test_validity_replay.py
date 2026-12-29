"""Check the direct adapter as well as the independently read pixels and parcel counts."""

import base64
import hashlib

import pytest
import replay_raster_validity as replay
from replay_change import ParcelLayer, analyze
from sa_spec import zh
from test_change import Q, pair
from test_zonal import parcels


def test_K18_03_authenticate_validity_inputs_before_extracting_generators(monkeypatch):
    items = {k: k.encode() for k in replay.HASHES}
    assert set(items) == {"tests/test_raster_validity.py", "smartgis/formats.py", "smartgis/raster.py"}
    monkeypatch.setattr(replay, "HASHES", {k: hashlib.sha256(v).hexdigest() for k, v in items.items()})
    for bad in items:
        with pytest.raises(ValueError, match="摘要"):
            replay.prepare(lambda name, changed=bad: items[name] + (b"!" if changed == name else b""))


def test_RS_D04_K18_03_adapter_keeps_whole_grid_counts_separate_from_parcel():
    files = dict(zip(("before", "after"), [base64.b64decode(f.content) for f in pair()], strict=True))
    region = ParcelLayer(parcels([(0, -20, 10, 0)]).content.encode(), 4547)
    data, outputs = analyze(files, Q, parcels=region)
    stats = data["statistics"]
    assert stats["validity"]["total"] == 8
    assert stats["area_m2"] == 200
    (row,) = stats["zonal"]["parcels"]
    assert row["valid"] == 2 and row["changed"] == 1 and row["changed_percent"] == 50
    assert row["changed_area_m2"] == 100 and "zonal.csv" in outputs
    assert "没有共同有效像元" in zh.ERRORS["pair_empty"]
