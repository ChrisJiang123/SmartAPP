"""Digest checks and comparison failures must work without a copy of the archive."""

import hashlib

import pytest
import replay_point_table as replay
from sa_tools.registry import execute
from test_site_columns import SELECTION, sites


def test_K18_03_require_csv_backend_digests(monkeypatch):
    paths = set(replay.HASHES)
    assert paths == {"core/sg_data/formats.py", "smartgis/csv_reading.py", "smartgis/site_columns.py"}
    data = {path: path.encode() for path in paths}
    monkeypatch.setattr(
        replay, "HASHES", {path: hashlib.sha256(raw).hexdigest() for path, raw in data.items()}
    )
    for name in paths:
        with pytest.raises(ValueError, match="摘要"):
            replay.prepare(lambda path, target=name: data[path] + (b"!" if path == target else b""))


@pytest.mark.parametrize(
    "field",
    ["bounds", "utf8Bytes", "utf8Sha256", "normalizedBytes", "normalizedSha256", "ignored", "count"],
)
def test_K18_03_detect_bad_reference_value(field):
    reply = execute("data.check", {}, [sites(**SELECTION)])
    evidence = replay.observed(reply)
    assert evidence["bounds"] == [500000, 3300000, 500000, 3300000]
    assert evidence["normalizedSha256"] == hashlib.sha256(b"id,x,y\n001,500000,3300000").hexdigest()
    replay.check(reply, evidence)
    with pytest.raises(AssertionError):
        replay.check(reply, {**evidence, field: None})
