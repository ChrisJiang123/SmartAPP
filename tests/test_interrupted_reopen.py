"""Keep the interruption proof linked to this installed session only."""

import hashlib
from pathlib import Path

import pytest

from tools.reopen_check import verify_interruption


def test_K11_04_interrupted_read_belongs_to_first_window(tmp_path: Path) -> None:
    frame = tmp_path / "reopen-1.png"
    frame.write_bytes(b"sample")
    capture = hashlib.sha256(frame.read_bytes()).hexdigest()
    record = {
        "capture": capture,
        "status": 200,
        "aborted": True,
        "sameHistory": True,
        "version": 1,
    }
    verify_interruption(tmp_path, record)
    for fault in [
        {"status": 403},
        {"status": 200.0},
        {"aborted": False},
        {"aborted": 1},
        {"sameHistory": False},
        {"version": True},
        {"version": 2},
        {"capture": "f" * 64},
        {"history": "do not save"},
    ]:
        with pytest.raises(ValueError):
            verify_interruption(tmp_path, {**record, **fault})
    for invalid in [None, {}, [record], {k: v for k, v in record.items() if k != "status"}]:
        with pytest.raises(ValueError):
            verify_interruption(tmp_path, invalid)
    frame.unlink()
    with pytest.raises(ValueError):
        verify_interruption(tmp_path, record)
    frame.write_bytes(b"other")
    with pytest.raises(ValueError):
        verify_interruption(tmp_path, record)
