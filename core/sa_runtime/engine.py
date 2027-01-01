"""Only this package speaks the pinned engine protocol."""

import hashlib
import json
import os
import queue
import subprocess
import sys
import threading
import time
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

type Message = dict[str, Any]
FROZEN = bool(getattr(sys, "frozen", False))
ASSETS = (Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parents[2]) / "runtime"
BUILTINS = frozenset(
    {
        "list_mcp_resources",
        "list_mcp_resource_templates",
        "read_mcp_resource",
        "message_user",
        "request_user_input_async",
        "send_message_to_user_async",
        "clock",
        "view_image",
    }
)


class EngineError(RuntimeError):
    pass


@dataclass(frozen=True)
class Event:
    kind: str
    text: str = ""


def translate(message: Message) -> Event | None:
    method, params = message.get("method"), message.get("params", {})
    if method == "configWarning" and "invalid configuration" in json.dumps(params).lower():
        raise EngineError("config")
    if method == "item/agentMessage/delta":
        return Event("text", params["delta"])
    if method == "item/tool/requestUserInput":
        return Event("question", params["questions"][0]["question"])
    if method in {"item/started", "item/completed"} and params["item"]["type"] == "mcpToolCall":
        return Event("step", "start" if method == "item/started" else "end")
    if method == "turn/completed":
        status = params["turn"]["status"]
        return Event("done" if status == "completed" else "error", status)
    if method == "error":
        return Event("error")
    return None


def verify_tools(tools: list[Message], allowed: set[str]) -> None:
    registered = set()
    for item in tools:
        name = item.get("name", item.get("type"))
        if name == "mcp__smartapp" and item.get("type") == "namespace":
            for inner in item.get("tools", []):
                if inner.get("type") != "function" or inner.get("name") not in allowed:
                    raise EngineError("tool")
                registered.add(inner["name"])
        elif name == "message_user" and item.get("type") == "namespace":
            nested = item.get("tools", [])
            if (
                len(nested) != 1
                or nested[0].get("type") != "function"
                or nested[0].get("name") != "request_user_input"
            ):
                raise EngineError("tool")
        elif name not in BUILTINS or item.get("type") not in {"function", name} or item.get("tools"):
            raise EngineError("tool")
    if not registered or registered != allowed:
        raise EngineError("missing")


def verify_binary(binary: Path) -> None:
    lock = json.loads((ASSETS / "engine.lock.json").read_text("utf-8"))
    with binary.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != lock["sha256"]:
            raise EngineError("hash")


def environment(root: Path, token: str) -> dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {"WINDIR", "SYSTEMROOT", "PATH", "COMSPEC", "PATHEXT", "TEMP", "TMP", "SYSTEMDRIVE"}
    }
    env.update(
        CODEX_HOME=str(root / "engine"),
        USERPROFILE=str(root / "profile"),
        HOME=str(root / "profile"),
        APPDATA=str(root / "profile" / "Roaming"),
        LOCALAPPDATA=str(root / "profile" / "Local"),
        PYTHONUTF8="1",
        SMARTAPP_GATEWAY_TOKEN=token,
    )
    return env


def configure(root: Path, port: int, python: Path, script: Path) -> None:
    if not 0 < port < 65536:
        raise EngineError("port")
    for sub in ("engine", "work", "profile"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    config = (ASSETS / "config.template.toml").read_text("utf-8")
    for key, val in {
        "MODELS_JSON": ASSETS / "models.json",
        "PYTHON": python,
        "GEO_TOOL": "--mcp" if FROZEN else script,
        "GATEWAY_URL": f"http://127.0.0.1:{port}/v1",
    }.items():
        config = config.replace(
            '"{{' + key + '}}"', json.dumps(str(val).replace("\\", "/"), ensure_ascii=False)
        )
    parsed = tomllib.loads(config)
    if (
        parsed["sandbox_mode"] != "read-only"
        or parsed["project_doc_max_bytes"] != 0
        or any(parsed["features"].values())
    ):
        raise EngineError("config")
    (root / "engine" / "config.toml").write_text(config, encoding="utf-8")


class Engine:
    def __init__(self, binary: Path, root: Path, secret: str, sink: Callable[[Event], None]) -> None:
        verify_binary(binary)
        self.sink = sink
        self.work = str(root / "work")
        self.inbox: queue.Queue[Message | None] = queue.Queue()
        self.ready = False
        self.proc = subprocess.Popen(
            [binary, "app-server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
            env=environment(root, secret),
            cwd=self.work,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.seq = 0
        threading.Thread(target=self._read, daemon=True).start()
        try:
            self.call(
                "initialize",
                {
                    "clientInfo": {"name": "smartapp", "title": "SmartApp", "version": "0.0.558"},
                    "capabilities": {"experimentalApi": True},
                },
            )
            self._send({"method": "initialized"})
        except BaseException:
            self.close()
            raise

    def _read(self) -> None:
        assert self.proc.stdout
        try:
            for line in self.proc.stdout:
                self.inbox.put(json.loads(line))
        finally:
            self.inbox.put(None)

    def _send(self, message: Message) -> None:
        assert self.proc.stdin
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def wait(self, match: Callable[[Message], bool], timeout: float = 40) -> Message:
        deadline = time.monotonic() + timeout
        try:
            while time.monotonic() < deadline:
                msg = self.inbox.get(timeout=max(0.01, deadline - time.monotonic()))
                if msg is None:
                    raise EngineError("closed")
                event = translate(msg)
                if event:
                    self.sink(event)
                if msg.get("method") == "mcpServer/startupStatus/updated":
                    params = msg["params"]
                    if params["status"] == "failed":
                        raise EngineError("startup")
                    if params.get("name") == "smartapp" and params["status"] == "ready":
                        self.ready = True
                if match(msg):
                    return msg
            raise EngineError("timeout")
        except queue.Empty as exc:
            self.close()
            raise EngineError("timeout") from exc
        except EngineError:
            self.close()
            raise

    def call(self, method: str, params: Message) -> Message:
        self.seq += 1
        self._send({"id": self.seq, "method": method, "params": params})
        msg = self.wait(lambda m: m.get("id") == self.seq and "method" not in m)
        if "error" in msg:
            raise EngineError(method)
        result: Message = msg["result"]
        return result

    def start(self) -> str:
        result = self.call(
            "thread/start",
            {
                "cwd": self.work,
                "approvalPolicy": "never",
                "sandbox": "read-only",
                "baseInstructions": "你是 SmartApp。只调用提供的地理命令，不作安全判定。",
            },
        )
        if not self.ready:
            self.wait(lambda _: self.ready)
        return str(result["thread"]["id"])

    def say(self, thread: str, text: str, active: str | None = None) -> str:
        args: Message = {"threadId": thread, "input": [{"type": "text", "text": text}]}
        if active:
            self.call("turn/steer", args | {"expectedTurnId": active})
            return active
        return str(self.call("turn/start", args)["turn"]["id"])

    def stop(self, thread: str, active: str) -> None:
        self.call("turn/interrupt", {"threadId": thread, "turnId": active})

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=10)
        if self.proc.stdin:
            self.proc.stdin.close()
