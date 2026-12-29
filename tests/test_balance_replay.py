"""Boundary checks for the optional archive replay. No old checkout required in CI."""

import json

import pytest
import replay_balance as replay
from test_coverage_export import covered
from test_uncovered import dataset


def test_K18_03_a_changed_test_or_generator_cannot_be_collected(monkeypatch):
    from hashlib import sha256

    names = list(replay.HASHES)
    assert len(names) == 3 and "tests/test_buffer_balance.py" in names
    parts = {name: name.encode() for name in names}
    monkeypatch.setattr(replay, "HASHES", {k: sha256(v).hexdigest() for k, v in parts.items()})
    for item in names:
        with pytest.raises(ValueError, match="摘要"):
            replay.prepare(lambda key, changed=item: parts[key] + (b"!" if key == changed else b""))


def test_K18_03_K01_05_area_rows_and_reopened_download_are_independent():
    parcels, sites = dataset()
    data = {"sites": sites.content.encode(), "parcels": parcels.content.encode()}
    result, files = replay.analyze(data, {"radius": 10, "source": 4547, "epsg": 4547})
    assert result["statistics"]["area_m2"] == 2000
    assert result["statistics"]["parcel_area_m2"] == 10000
    assert result["statistics"]["uncovered_m2"] == 8000
    assert result["rows"] == [["0", 10000, 2000, 20, 8000]] and result["row_count"] == 1
    assert covered(files["coverage.gpkg"])[0][1] == 2000
    assert "0,10000.0,2000.0,20.0,8000.0" in files["parcels.csv"].decode("utf-8-sig")
    assert json.loads(data["parcels"])["features"][0]["id"] == "0"


def test_K18_03_every_csv_row_is_checked_even_after_the_old_preview_limit():
    row = {"id": "A", "area": 5.0, "covered": 1.0, "remaining": 4.0}
    data = [row] * 101
    header = b"parcel_id,area_m2,covered_m2,percent,uncovered_m2\r\n"
    correct = header + b"A,5,1,20,4\r\n" * 101
    assert len(replay.verify_table(data, correct)) == 100
    for changed in (correct[:-12], correct.replace(b"A,5", b"B,5"), correct[:-3] + b"0\r\n"):
        with pytest.raises((ValueError, AssertionError)):
            replay.verify_table(data, changed)
