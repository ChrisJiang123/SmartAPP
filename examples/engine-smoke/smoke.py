"""对话引擎冒烟验证：不需要任何账号和 key。

  npm install @openai/codex@0.180.0
  pip install "mcp>=2"
  python smoke.py                       # 自动找 node_modules 里的引擎
  python smoke.py --engine 路径\\codex.exe

T01 里把它扩成 runtime/contract-tests/，每次升级引擎都要跑。
"""
import argparse
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

import mock_model

HERE = Path(__file__).resolve().parent
RUN = HERE / ".run"
# 引擎自带、允许出现的工具；其余只能是 smartapp 的。多出任何一个都算失败。
ALLOWED_TOOLS = {"list_mcp_resources", "list_mcp_resource_templates", "read_mcp_resource", "message_user",
                 "request_user_input_async", "send_message_to_user_async", "clock", "view_image", "mcp__smartapp"}


class Engine:
    def __init__(self, binary: str, home: Path) -> None:
        env = {k: v for k, v in os.environ.items() if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}
        env |= {"CODEX_HOME": str(home), "SMARTAPP_GATEWAY_TOKEN": "local-test"}
        self.proc = subprocess.Popen([binary, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=env)
        self.inbox: queue.Queue[dict[str, Any]] = queue.Queue()
        self.events: list[dict[str, Any]] = []
        self.seq = 0
        threading.Thread(target=self._read, daemon=True).start()
        self.call("initialize", {"clientInfo": {"name": "smartapp", "title": "SmartApp", "version": "0.1"},
                                 "capabilities": {"experimentalApi": True}})
        self._send({"method": "initialized"})

    def _read(self) -> None:
        assert self.proc.stdout
        for line in self.proc.stdout:
            self.inbox.put(json.loads(line))

    def _send(self, message: dict[str, Any]) -> None:
        assert self.proc.stdin
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def until(self, match: Callable[[dict[str, Any]], bool], timeout: float = 60) -> dict[str, Any]:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                message = self.inbox.get(timeout=0.5)
            except queue.Empty:
                continue
            if "method" in message:
                self.events.append(message)
            if match(message):
                return message
        raise TimeoutError("等不到引擎的回应")

    def call(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self.seq += 1
        want = self.seq
        self._send({"id": want, "method": method, "params": params})
        reply = self.until(lambda m: m.get("id") == want and "method" not in m)
        if "error" in reply:
            raise RuntimeError(f"{method}：{reply['error']['message']}")
        return reply["result"]

    def event(self, method: str) -> dict[str, Any]:
        return self.until(lambda m: m.get("method") == method)["params"]

    def warnings(self) -> list[str]:
        return [json.dumps(e["params"], ensure_ascii=False) for e in self.events if e["method"] == "configWarning"]

    def close(self) -> None:
        self.proc.terminate()
        self.proc.wait(timeout=10)


def find_engine() -> str:
    """直接找引擎本体，不用 npm 的启动脚本：在 Windows 上结束脚本不会结束引擎进程。"""
    name = "codex.exe" if os.name == "nt" else "codex"
    for path in (HERE / "node_modules" / "@openai").glob(f"codex-*/vendor/*/bin/{name}"):
        return str(path)
    sys.exit("没找到引擎，先在本目录运行 npm install @openai/codex@0.180.0")


def write_home(home: Path, gateway: str, extra: str = "") -> None:
    home.mkdir(parents=True, exist_ok=True)
    text = (HERE / "config.template.toml").read_text(encoding="utf-8")
    values = {"MODELS_JSON": HERE / "models.json", "GATEWAY_URL": gateway, "PYTHON": sys.executable, "GEO_TOOL": HERE / "geo_tool.py"}
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value).replace("\\", "/"))
    (home / "config.toml").write_text(extra + text, encoding="utf-8")


def digest(folder: Path) -> str:
    """用户自己的 Codex 目录：看目录有没有被新建，配置和登录文件有没有被动过。"""
    files = [folder / n for n in ("config.toml", "auth.json") if (folder / n).exists()]
    return "|".join([str(folder.exists()), *(hashlib.sha256(f.read_bytes()).hexdigest() for f in files)])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", default=None)
    binary = parser.parse_args().engine or find_engine()
    shutil.rmtree(RUN, ignore_errors=True)
    (RUN / "work").mkdir(parents=True)
    own_codex = Path.home() / ".codex"
    before = digest(own_codex)

    server, gateway = mock_model.start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    results: list[tuple[str, bool]] = []

    def check(name: str, ok: bool) -> None:
        results.append((name, ok))
        print(("通过  " if ok else "失败  ") + name, flush=True)

    write_home(RUN / "home", gateway)
    engine = Engine(binary, RUN / "home")
    thread = engine.call("thread/start", {"cwd": str(RUN / "work"), "approvalPolicy": "never", "sandbox": "read-only",
                                          "baseInstructions": "你是 SmartApp。"})["thread"]["id"]
    engine.until(lambda m: m.get("method") == "mcpServer/startupStatus/updated" and m["params"]["status"] == "ready")
    check("配置有效，没有退回默认值", not any("Invalid configuration" in w for w in engine.warnings()))

    def say(text: str) -> str:
        return engine.call("turn/start", {"threadId": thread, "input": [{"type": "text", "text": text}]})["turn"]["id"]

    turn = say("这是外业点，按 1:500 出图")
    engine.until(lambda m: m.get("method") == "item/started" and m["params"]["item"]["type"] == "mcpToolCall")
    engine.call("turn/steer", {"threadId": thread, "expectedTurnId": turn, "input": [{"type": "text", "text": "等高距改成 0.5"}]})
    done = engine.event("turn/completed")
    finished = [e["params"]["item"] for e in engine.events if e["method"] == "item/completed"]
    check("一句话 → 调用地理工具 → 用结果回答", done["turn"]["status"] == "completed"
          and any(i["type"] == "mcpToolCall" and i["status"] == "completed" for i in finished)
          and any(i["type"] == "agentMessage" and "27" in i["text"] for i in finished))
    check("执行中插话", "等高距改成 0.5" in json.dumps(mock_model.REQUESTS[-1]["input"], ensure_ascii=False))

    first = mock_model.REQUESTS[0]
    tools = {t.get("name") or t.get("type") for t in first["tools"]}
    check(f"工具白名单（多出的：{sorted(tools - ALLOWED_TOOLS) or '无'}）", tools <= ALLOWED_TOOLS and "mcp__smartapp" in tools)
    check("没有把工作目录发给模型", str(RUN / "work").replace("\\", "\\\\") not in json.dumps(first["input"], ensure_ascii=False))

    turn = say("再来一次")
    engine.until(lambda m: m.get("method") == "item/started" and m["params"]["item"]["type"] == "mcpToolCall")
    engine.call("turn/interrupt", {"threadId": thread, "turnId": turn})
    check("随时停止", engine.event("turn/completed")["turn"]["status"] == "interrupted")
    engine.close()

    engine = Engine(binary, RUN / "home")
    resumed = engine.call("thread/resume", {"threadId": thread})["thread"]
    check("关掉重开后续接", "1:500" in json.dumps(resumed["turns"], ensure_ascii=False))
    check("分叉", engine.call("thread/fork", {"threadId": thread})["thread"]["id"] != thread)
    engine.call("thread/revert", {"threadId": thread, "beforeTurnId": resumed["turns"][-1]["id"]})
    check("回退", True)
    engine.close()

    write_home(RUN / "bad", gateway, extra='sandbox_mode_typo_test = "x"\nmodel_context_window = "不是数字"\n')
    engine = Engine(binary, RUN / "bad")
    try:
        engine.until(lambda m: m.get("method") == "configWarning" and "Invalid configuration" in json.dumps(m), timeout=15)
        check("配置写错时能从告警里发现（发现后必须停止引擎）", True)
    except TimeoutError:
        check("配置写错时能从告警里发现（发现后必须停止引擎）", False)
    engine.close()

    check("没有动用户自己的 ~/.codex", digest(own_codex) == before)
    server.shutdown()
    failed = [name for name, ok in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} 通过")
    return 1 if failed else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
