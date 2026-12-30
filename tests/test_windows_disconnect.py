"""An interrupted local HTTP connection must not keep the desktop service alive."""

import os
import secrets
import subprocess
import sys
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

import pytest

# Model the exact Windows error at the final shutdown of an accepted socket.
# Limit this to the disposable service. Do not alter the client's own socket.
RESET = """
import socket
from sa_server.__main__ import main

shutdown = socket.socket.shutdown

def reset(sock, how):
    if sock.family == socket.AF_INET and how == socket.SHUT_RDWR:
        raise ConnectionResetError(10054, "connection reset at final shutdown")
    return shutdown(sock, how)

socket.socket.shutdown = reset
main()
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Windows desktop service")
def test_K11_04_disconnect_does_not_hold_the_desktop_open(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    ui.mkdir()
    env = os.environ.copy()
    env.pop("SMARTAPP_PROJECT", None)
    env.update(
        PYTHONPATH=str(Path(__file__).resolve().parents[1] / "core"),
        PYTHONUTF8="1",
        SMARTAPP_UI=str(ui),
        SMARTAPP_DATA=str(tmp_path / "本机"),
    )
    secret = secrets.token_hex(32)
    with subprocess.Popen(
        [sys.executable, "-c", RESET],
        env=env,
        cwd=tmp_path,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf8",
    ) as server:
        pipe, output = server.stdin, server.stdout
        assert pipe and output
        try:
            pipe.write(secret + "\n")
            pipe.flush()
            origin = urlsplit(output.readline().strip())
            assert origin.hostname == "127.0.0.1" and origin.port
            with closing(HTTPConnection(origin.hostname, origin.port, timeout=8)) as client:
                client.request(
                    "GET",
                    "/api/chats",
                    headers={"Authorization": "Bearer " + secret, "Connection": "close"},
                )
                response = client.getresponse()
                assert response.status == 200
                assert response.read() == b"[]"
            pipe.write("shutdown\n")
            pipe.flush()
            assert server.wait(timeout=8) == 0
        finally:
            if server.poll() is None:
                server.kill()
                server.wait(timeout=8)
