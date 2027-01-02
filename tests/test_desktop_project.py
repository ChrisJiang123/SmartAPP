"""Read a saved version from a closed copy using the real desktop service."""

import shutil
from contextlib import contextmanager

import httpx
import pytest
from sa_tools.open_project import open_existing
from test_windows_disconnect import service

SELECT = """
import os, sys
os.environ["SMARTAPP_PROJECT"] = sys.argv.pop()
from sa_server.__main__ import main
main()
"""


@contextmanager
def desktop(root, *, explicit=True, project=None):
    root.mkdir()
    args = ["-m", "sa_server"] if project is None else ["-c", SELECT, str(project)]
    with (
        service(root, args, explicit) as (_, _, headers),
        httpx.Client(base_url=headers["Origin"], headers=headers, trust_env=False) as client,
    ):
        yield client


def turn(client, key, text):
    uri = "/api/chats/" + key
    state = client.post(uri + "/say", json={"text": text}).raise_for_status().json()
    for _ in range(40):
        if not state["busy"]:
            return state["current"]
        state = client.get(uri, headers={"X-SmartApp-Wait": "progress"}).raise_for_status().json()
    raise AssertionError("desktop service still busy")


@pytest.mark.parametrize("explicit", [True, False])
def test_K01_01_K01_05_K03_04_close_copy_reopen_undo(tmp_path, explicit):
    root = tmp_path / "默认"
    source = root / "本机" / "SmartApp.smartapp"
    copy = tmp_path / "另一台电脑 智能地图.smartapp"
    with desktop(root, explicit=explicit) as client:
        key = client.post("/api/chats").raise_for_status().json()["id"]
        first = turn(client, key, "用示例数据试试")
        assert first["version"] == 1
        assert (source / "project.db-wal").is_file()
        second = turn(client, key, "改成 500 米")
        assert second["version"] == 2 and second["parent"] == 1
    assert not (source / "project.db-wal").exists()
    shutil.copytree(source, copy)
    with desktop(tmp_path / "手动打开", explicit=explicit, project=copy) as client:
        latest = client.get("/api/chats/" + key).raise_for_status().json()
        assert latest["current"] == second
        assert turn(client, key, "撤销") == first
        assert (copy / "project.db-wal").is_file()
    assert not (copy / "project.db-wal").exists()
    assert open_existing(copy).read(key, strict_result=True)["current"] == first
    assert open_existing(source).read(key, strict_result=True)["current"] == second
