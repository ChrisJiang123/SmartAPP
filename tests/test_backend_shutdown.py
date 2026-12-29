"""Exercise the private pipe with a live service and a writer that stays open."""

import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("explicit", [True, False])
def test_K01_05_K18_03_desktop_shutdown_and_parent_exit(tmp_path, explicit):
    ui = tmp_path / "ui"
    ui.mkdir()
    core = Path(__file__).resolve().parents[1] / "core"
    env = os.environ.copy()
    env.pop("SMARTAPP_PROJECT", None)
    env.update(
        PYTHONPATH=str(core), SMARTAPP_UI=str(ui), SMARTAPP_DATA=str(tmp_path / "本机"), PYTHONUTF8="1"
    )
    with subprocess.Popen(
        [sys.executable, "-m", "sa_server"],
        env=env,
        cwd=tmp_path,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf8",
    ) as server:
        pipe = server.stdin
        try:
            pipe.write(secrets.token_hex(32) + "\n")
            pipe.flush()
            assert server.stdout.readline().startswith("http://127.0.0.1:")
            assert server.poll() is None
            if explicit:
                pipe.write("shutdown\n")
                pipe.flush()
            else:
                pipe.close()
            assert server.wait(timeout=8) == 0
            assert pipe.closed != explicit
        finally:
            pipe.close()
            if server.poll() is None:
                try:
                    server.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=8)
