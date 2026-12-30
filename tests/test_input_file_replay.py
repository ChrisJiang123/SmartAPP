"""The archived transport reader is checked against exact bytes, independent of trial data."""

import base64
import hashlib

import pytest
import replay_inputs as comparison


def test_K18_03_reader_and_contract_checked_before_execution(monkeypatch):
    paths = {"smartgis/input_files.py", "tests/test_input_contract.py"}
    assert set(comparison.HASHES) == paths
    blobs = {p: p.encode() for p in paths}
    monkeypatch.setattr(
        comparison, "HASHES", {k: hashlib.sha256(v).hexdigest() for k, v in blobs.items()}
    )
    for bad in paths:
        with pytest.raises(ValueError, match="摘要"):
            comparison.prepare(lambda k, need=bad: blobs[k] + (b"!" if k == need else b""))


@pytest.mark.parametrize("length", [1, 2, 3, 4, 24575, 24576, 24577, 49151, 49152, 49153])
def test_K18_03_compare_block_and_whole_payloads(length):
    raw = bytes(i % 256 for i in range(length))
    text = base64.b64encode(raw).decode("ascii")
    comparison.compare({"points": text}, {"points": raw})
    with pytest.raises(AssertionError):
        comparison.compare({"points": text}, {"points": raw[:-1] + bytes([raw[-1] ^ 1])})
    with pytest.raises(AssertionError):
        comparison.compare({"points": text}, {"sites": raw})


@pytest.mark.parametrize("bad", ["a", "Zg==\n", "YQ======", "====", "Zm9=", "中文文件"])
def test_K18_03_reject_invalid_transport_without_reading_raster(bad):
    comparison.reject(bad)
    with pytest.raises(AssertionError):
        comparison.reject("YWJj")
