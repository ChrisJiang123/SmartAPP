"""Pinned archive checks remap imports only and never run in the source checkout."""

import subprocess
from hashlib import sha256

import pytest

from tools import replay_migrated as replay


def test_K18_03_only_the_known_import_path_changes():
    before = b'from wherever import role\n\ndef test_value():\n    assert role("abc") == "ABC"\n'
    expected = before.replace(b"from wherever ", b"from sa_crs ")
    fixture = replay.Suite(sha256(before).hexdigest(), "from wherever import ", "from sa_crs import ")
    assert replay.redirect(fixture, before) == expected
    with pytest.raises(ValueError):
        replay.redirect(fixture, before.replace(b"ABC", b"abc"))
    with pytest.raises(ValueError):
        replay.redirect(fixture._replace(old="from unknown import "), before)


@pytest.mark.parametrize("bad", [0, 1, 2, 3])
def test_K18_03_all_four_must_match_before_launch(monkeypatch, tmp_path, bad):
    calls = []
    files = {}
    for i in range(4):
        data = f"from fake import run\n\ndef test_{i}():pass\n".encode()
        files[f"test_{i}.py"] = (
            replay.Suite(sha256(data).hexdigest(), "from fake import ", "from math import "),
            data,
        )
    monkeypatch.setattr(replay, "SUITES", {key: value[0] for key, value in files.items()})

    def reader(archive, name):
        assert archive == tmp_path
        data = files[name][1]
        return data + b"# drift" if name == f"test_{bad}.py" else data

    monkeypatch.setattr(replay, "read_blob", reader)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: calls.append(args))
    with pytest.raises(ValueError):
        replay.run(tmp_path)
    assert not calls and not list(tmp_path.iterdir())


def test_K18_03_synthetic_run_reads_current_modules_and_propagates_test_status(monkeypatch, tmp_path):
    data = b'from old import check_id\n\ndef test_input():\n    assert check_id("001")=="001"\n'
    for expected in (0, 1):
        specimen = data if expected == 0 else data.replace(b'=="001"', b'=="1"')
        monkeypatch.setattr(
            replay,
            "SUITES",
            {
                "test_id.py": replay.Suite(
                    sha256(specimen).hexdigest(), "from old import ", "from sa_data.formats import "
                )
            },
        )
        monkeypatch.setattr(replay, "read_blob", lambda root, name, blob=specimen: blob)
        assert replay.run(tmp_path) == expected
    assert not list(tmp_path.iterdir())
