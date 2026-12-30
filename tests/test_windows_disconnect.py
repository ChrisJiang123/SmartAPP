"""An interrupted local HTTP connection must not keep the desktop service alive."""

import json
import os
import secrets
import socket
import struct
import subprocess
import sys
from collections.abc import Iterator
from contextlib import closing, contextmanager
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


@contextmanager
def service(
    tmp_path: Path, args: list[str], explicit: bool
) -> Iterator[tuple[str, int, dict[str, str]]]:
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
        [sys.executable, *args],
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
            headers = {"Authorization": "Bearer " + secret, "Origin": origin.geturl()}
            yield origin.hostname, origin.port, headers
            if explicit:
                pipe.write("shutdown\n")
                pipe.flush()
            else:
                pipe.close()
            assert server.wait(timeout=8) == 0
        finally:
            if server.poll() is None:
                server.kill()
                server.wait(timeout=8)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows desktop service")
@pytest.mark.parametrize("explicit", [True, False])
def test_K11_04_disconnect_does_not_hold_the_desktop_open(tmp_path: Path, explicit: bool) -> None:
    with (
        service(tmp_path, ["-c", RESET], explicit) as (host, port, headers),
        closing(HTTPConnection(host, port, timeout=8)) as client,
    ):
        client.request("GET", "/api/chats", headers={**headers, "Connection": "close"})
        response = client.getresponse()
        assert response.status == 200
        assert response.read() == b"[]"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows desktop service")
@pytest.mark.parametrize("explicit", [True, False])
def test_K11_04_early_close_then_reopen_the_same_project(tmp_path: Path, explicit: bool) -> None:
    with service(tmp_path, ["-m", "sa_server"], explicit) as (host, port, headers):
        payload = b"x" * (1024 * 1024)
        (tmp_path / "ui" / "read.bin").write_bytes(payload)
        with closing(HTTPConnection(host, port, timeout=8)) as client:
            client.request("POST", "/api/chats", headers=headers)
            created = client.getresponse()
            assert created.status == 200
            created.read()
            client.request("GET", "/api/chats", headers=headers)
            initial = client.getresponse()
            assert initial.status == 200
            history = initial.read()
            assert len(json.loads(history)) == 1
        # Exercise a real reset on the private loopback service. Close with
        # unread bytes still in the response rather than draining it first.
        with closing(HTTPConnection(host, port, timeout=8)) as client:
            client.request("GET", "/read.bin", headers=headers)
            response = client.getresponse()
            assert response.status == 200 and response.length == len(payload)
            assert response.read(1) == b"x"
            assert client.sock is not None
            client.sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("HH", 1, 0))
        with closing(HTTPConnection(host, port, timeout=8)) as client:
            client.request("GET", "/api/chats", headers=headers)
            resumed = client.getresponse()
            assert resumed.status == 200
            assert resumed.read() == history
