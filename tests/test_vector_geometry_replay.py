"""Keep the known contact discrepancy visible to the parity reviewer."""

import hashlib

import pytest
import replay_vector_geometry as review


def test_K18_03_require_original_geometry_and_fixture_sources(monkeypatch):
    paths = set(review.HASHES)
    assert paths == {
        "tests/test_vector_inspection.py",
        "smartgis/vector.py",
        "smartgis/parcel_geometry.py",
    }
    raw = {path: path.encode() for path in paths}
    monkeypatch.setattr(review, "HASHES", {k: hashlib.sha256(v).hexdigest() for k, v in raw.items()})
    for path in raw:
        with pytest.raises(ValueError, match="摘要"):
            review.prepare(lambda key, bad=path: raw[key] + (b"!" if key == bad else b""))


def test_K18_03_K18_04_contact_difference_preserves_original_outcome():
    second = (10 - 5e-10, 0, 20, 10)
    result = review.contact(second, False)
    assert result["archived"] == "accepted" and result["current"] == "overlap"
    assert 0 < result["area_m2"] < 1e-8
    assert not result["matches"]
    with pytest.raises(AssertionError):
        review.contacts([(second, False), (second, False)])
    assert review.contact((10, 10, 20, 20), False)["matches"]
    assert review.contact((10 - 2e-9, 0, 20, 10), True)["matches"]


def test_K18_03_geometry_diagnostics_require_correct_position_and_specific_reason():
    review.invalid(None, "空几何")
    review.invalid({"type": "Polygon", "coordinates": []}, "空几何")
    with pytest.raises(AssertionError):
        review.invalid(None, "坐标不是数值")


def test_K18_03_K18_04_receipt_names_unresolved_parcel_contact(tmp_path, monkeypatch, capsys):
    import json
    import subprocess

    from tools import replay_migration

    def compare(argv, **kwargs):
        strict = "tests/replay_vector_geometry.py" in argv and "--require-contact-parity" in argv
        return subprocess.CompletedProcess(argv, int(strict))

    monkeypatch.setattr(replay_migration.subprocess, "run", compare)
    for strict in (False, True):
        args = ["--archive", str(tmp_path)]
        if strict:
            args.append("--require-contact-parity")
        assert replay_migration.main(args) == int(strict)
        data = json.loads(capsys.readouterr().out)
        assert data["contactParityRequired"] is strict
        assert data["contactReview"] == {"document": "docs/questions.md", "question": 7}
        assert data["passed"] is not strict
