"""The archived reason and current quote may differ, but the value and role must agree."""

import hashlib

import pytest
import replay_parameter_records as replay


def test_K18_03_verify_both_sources_and_the_source_record_contract(monkeypatch):
    assert set(replay.HASHES) == {
        "core/sg_spec/parameter_sources.py",
        "smartgis/parameter_sources.py",
        "tests/test_source_records.py",
    }
    data = {k: k.encode() for k in replay.HASHES}
    monkeypatch.setattr(replay, "HASHES", {k: hashlib.sha256(v).hexdigest() for k, v in data.items()})
    for bad in data:
        with pytest.raises(ValueError, match="摘要"):
            replay.prepare(lambda k, target=bad: data[k] + (b"!" if k == target else b""))


@pytest.mark.parametrize(
    "reason,source,words", [("需求提取", "user", "0.3公里"), ("按要求采用预设", "default", "半径你定")]
)
def test_K07_03_K18_03_agreement_requires_origin_and_type(reason, source, words):
    reference = {"value": 300.0, "source": reason}
    proof = {"turn": 1, "quote": words}
    data = {"source": source, "value": 300.0}
    if source == "user":
        data.update(proof)
    else:
        data["delegation"] = proof
    replay.radius_match(reference, data, words)
    for field, value in [("value", 300), ("value", 299.0), ("source", "unknown")]:
        with pytest.raises(AssertionError):
            replay.radius_match(reference, {**data, field: value}, words)
    with pytest.raises(AssertionError):
        replay.radius_match(reference, data, "半径改为300米")
