"""Replay fixed inputs without reading the archive working tree or keeping a project."""

import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest
import replay_pinned_samples as pinned

EXPECTED = {
    "points": {"badRows": 2, "versions": 1, "files": 2},
    "coordinates": {"accepted": 12, "blocked": 12, "matched": 12},
    "flows": {"completed": 120, "blocked": 30, "reopened": 150},
}


def sources(monkeypatch):
    raw = {name: ("测试-" + name).encode() for name in pinned.HASHES}
    monkeypatch.setattr(
        pinned, "HASHES", {name: hashlib.sha256(content).hexdigest() for name, content in raw.items()}
    )
    return raw


def test_K01_08_K18_03_check_five_inputs_before_conversion(monkeypatch):
    files = sources(monkeypatch)
    assert set(files) == {
        "bench/coordinates/m0-12.jsonl",
        "bench/nlu/m0-150.jsonl",
        "examples/points/01-check-UTF8.csv",
        "examples/points/02-ready-GB18030.csv",
        "examples/points/parcels.geojson",
    }
    monkeypatch.setattr(pinned, "rehearse", lambda *_: pytest.fail("conversion cannot begin"))
    for bad in files:
        with pytest.raises(ValueError, match="摘要"):
            pinned.replay(lambda key, name=bad: files[key] + (b"!" if key == name else b""))


@pytest.mark.parametrize("case", ["valid", "missed", "wrong", "rename", "blocked", "modified"])
def test_K18_03_K01_08_fixed_result_and_private_cleanup(monkeypatch, case):
    files = sources(monkeypatch)
    seen = []

    def run(root, out):
        assert not out.exists() and not out.is_relative_to(root)
        assert {
            p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()
        } == files
        seen.extend([root, out])
        out.mkdir()
        response = deepcopy(EXPECTED)
        if case == "missed":
            response["flows"]["reopened"] -= 1
        if case == "wrong":
            response["coordinates"]["matched"] -= 1
        if case == "rename":
            response["points"]["versions"] = 2
        if case == "blocked":
            response["flows"]["completed"] -= 1
            response["flows"]["blocked"] += 1
        if case == "modified":
            (root / next(iter(files))).write_bytes(b"changed")
        (out / "report.json").write_text(json.dumps(response), encoding="utf8")
        return response

    monkeypatch.setattr(pinned, "rehearse", run)
    if case == "valid":
        assert pinned.replay(files.__getitem__) == EXPECTED
    else:
        with pytest.raises(ValueError):
            pinned.replay(files.__getitem__)
    assert seen and not any(Path(p).exists() for p in seen)
