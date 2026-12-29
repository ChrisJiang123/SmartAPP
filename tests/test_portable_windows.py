"""Check the same transport as the two Windows jobs using separate interpreter processes."""

import os
import subprocess
import sys

import pytest
from portable_windows import consume


def test_K01_01_K01_04_K01_05_windows_project_copy(tmp_path):
    env = dict(
        os.environ,
        GITHUB_OUTPUT=str(tmp_path / "job-output.txt"),
        PYTHONPATH=os.pathsep.join(["core", "."]),
        PYTHONUTF8="1",
    )
    task = [sys.executable, "tests/portable_windows.py"]
    subprocess.run([*task, "make"], env=env, check=True)
    key, payload = (tmp_path / "job-output.txt").read_text(encoding="ascii").strip().split("=", 1)
    assert key == "project" and 0 < len(payload) < 32000
    env.pop("GITHUB_OUTPUT")
    env["SMARTAPP_TEST_TRANSFER"] = payload
    response = subprocess.run([*task, "check"], env=env, check=True, capture_output=True)
    assert b"project verified" in response.stdout and payload.encode() not in response.stdout
    with pytest.raises(ValueError):
        consume("f" * 64 + payload[64:])


@pytest.mark.parametrize("bad", ["", "not-an-archive", "1" * 64 + ":AAAA"])
def test_K01_01_incomplete_inter_job_copy(bad):
    with pytest.raises(ValueError):
        consume(bad)
