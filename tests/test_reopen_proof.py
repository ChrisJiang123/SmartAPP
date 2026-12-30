"""Fresh processes must render the same version after reopening a project."""

import hashlib
from copy import deepcopy

import pytest
from sa_tools.registry import sample_files

from tools.reopen_check import verify


def fixture(path):
    hashes = sorted(hashlib.sha256(f.content.encode()).hexdigest() for f in sample_files())
    rows = []
    for index, (before, after, count) in enumerate([(None, 1, 8), (1, 2, 11), (2, 1, 8), (1, 2, 11)], 1):
        image = path / f"reopen-{index}.png"
        image.write_bytes(b"screenshot " + bytes([index]))
        rows.append(
            {
                "initial": before,
                "version": after,
                "parcels": count,
                "openedParcels": None if before is None else rows[-1]["parcels"],
                "sourceHashes": hashes.copy(),
                "capture": hashlib.sha256(image.read_bytes()).hexdigest(),
                "serviceClosed": True,
            }
        )
    return rows


def test_K01_01_K01_04_K01_05_K11_04_summary_excludes_synthetic_hashes(tmp_path):
    evidence = fixture(tmp_path)
    assert verify(tmp_path, evidence) == {
        "windows": 4,
        "files": 2,
        "versions": [1, 2, 1, 2],
        "parcels": [8, 11, 8, 11],
    }


@pytest.mark.parametrize(
    "fault",
    [
        "base",
        "undo",
        "count",
        "changed",
        "old",
        "missing",
        "stale",
        "type",
        "exit",
        "attachment",
        "same",
        "file",
        "extra",
        "negative",
    ],
)
def test_K01_01_K01_04_K01_05_K11_04_reopen_requires_fresh_windows(tmp_path, fault):
    sequence = deepcopy(fixture(tmp_path))
    if fault == "base":
        sequence[1]["initial"] = 2
    elif fault == "undo":
        sequence[2]["version"] = 2
    elif fault == "count":
        sequence[-1]["parcels"] += 1
    elif fault == "changed":
        sequence[1]["sourceHashes"][0] = "f" * 64
    elif fault == "old":
        sequence[3]["openedParcels"] = 11
    elif fault == "missing":
        sequence.pop()
    elif fault == "stale":
        sequence[2]["capture"] = sequence[0]["capture"]
    elif fault == "type":
        sequence[0]["version"] = True
    elif fault == "exit":
        sequence[3]["serviceClosed"] = 1
    elif fault == "attachment":
        sequence[2]["sourceHashes"].pop()
    elif fault == "same":
        for i in (1, 3):
            sequence[i]["parcels"] = 8
        sequence[2]["openedParcels"] = 8
    elif fault == "file":
        (tmp_path / "reopen-1.png").write_bytes(b"different")
    elif fault == "extra":
        sequence[3]["text"] = "private"
    else:
        sequence[2]["parcels"] = -1
    with pytest.raises(ValueError):
        verify(tmp_path, sequence)
