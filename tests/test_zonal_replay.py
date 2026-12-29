"""The archived six-class ledger must be checked against actual rows and exports."""

import base64
import csv
import hashlib
import io

import pytest
import replay_zonal
from replay_change import ParcelLayer
from test_change import Q, pair
from test_zonal import parcels


def test_K18_03_stop_before_collecting_zonal_tests_from_a_changed_blob(monkeypatch):
    data = {k: k.encode() for k in replay_zonal.HASHES}
    assert set(data) == {"tests/test_zonal.py", "smartgis/formats.py", "smartgis/raster.py"}
    monkeypatch.setattr(
        replay_zonal, "HASHES", {k: hashlib.sha256(v).hexdigest() for k, v in data.items()}
    )
    for bad in data:
        with pytest.raises(ValueError, match="摘要"):
            replay_zonal.prepare(
                lambda name, changed=bad: data[name] + (b"!" if changed == name else b"")
            )


def test_K18_03_six_class_export_uses_the_full_ledger():
    raw = dict(zip(("before", "after"), [base64.b64decode(f.content) for f in pair()], strict=True))
    layer = ParcelLayer(parcels([(0, -20, 10, 0), (30, -10, 40, 0)]).content.encode(), 4547)
    result, files = replay_zonal.analyze(raw, Q, parcels=layer)
    data = result["statistics"]["zonal"]
    assert data["inside"]["pixels"] == 3 and data["outside"]["pixels"] == 5
    a, b = data["parcels"]
    assert a["valid_pixel_percent"] == 100 and a["changed_percent"] == 50
    assert b["coverage_status"] == "no_valid" and b["both_invalid"] == 1
    assert b["changed_area_m2"] is None
    exported = list(csv.DictReader(io.StringIO(files["zonal.csv"].decode("utf-8-sig"))))
    assert exported[0]["parcel_id"] == a["parcel_id"] and exported[1]["changed_area_m2"] == ""
    assert exported[-1]["zone_type"] == "outside" and int(exported[-1]["pixels"]) == 5
    assert "请勿按零变化处理" in "".join(result["quality"])
