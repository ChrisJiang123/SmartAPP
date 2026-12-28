"""Responses to standard Chat Completions. Received input and files never get forwarded."""

import json
import secrets
import threading
import tomllib
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
from sa_spec.models import Json

from sa_gateway.vault import record

ENDPOINT = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
TOOL = {
    "type": "function",
    "function": {
        "name": "prepare_job",
        "description": "按用户选择的方位准备地块距离查询",
        "parameters": {
            "type": "object",
            "properties": {"side": {"type": "string", "enum": ["east", "west", "all"]}},
            "required": ["side"],
            "additionalProperties": False,
        },
    },
}
DIRECTIONS = {"east": "东侧", "west": "西侧", "all": "全部"}


def payload(config: Path, side: str, role: str = "planner") -> Json:
    # Construct D0 from a finite vocabulary. Never serialize the user's text, values, paths or tool output.
    if side not in DIRECTIONS:
        raise PermissionError
    model = tomllib.loads(config.read_text("utf-8"))["models"][role]
    return {
        "model": model,
        "thinking": {"type": "disabled"},
        "stream": False,
        "tools": [TOOL],
        "messages": [
            {"role": "system", "content": "请调用 prepare_job 一次选择查询方位。无需输出其他内容。"},
            {"role": "user", "content": "查询指定距离内的地块，范围：" + DIRECTIONS[side]},
        ],
    }


def standard_api(body: Json, key: str) -> Json:
    with httpx.Client(trust_env=False, timeout=25, follow_redirects=False) as client:
        reply = client.post(ENDPOINT, json=body, headers={"Authorization": "Bearer " + key})
        reply.raise_for_status()
        result: Json = reply.json()
        return result


def inspect_level(value: object) -> int:
    if isinstance(value, dict):
        if value.get("type") in {
            "input_image",
            "input_file",
            "image_url",
            "file",
            "screenshot",
            "mark",
        } or value.keys() & {"image_url", "file_data", "coordinates", "screenshot", "geometry"}:
            return 2
        if value.keys() & {"samples", "sample_values", "attributes", "file_name", "filename", "path"}:
            return 1
        return max((inspect_level(v) for v in value.values()), default=0)
    if isinstance(value, list):
        return max((inspect_level(v) for v in value), default=0)
    return 0


class Bridge:
    def __init__(
        self,
        config: Path,
        audit: Path,
        authorize: Callable[[], str],
        check: Callable[[list[Json]], None],
        side: str,
        provider: Callable[[Json, str], Json] = standard_api,
    ) -> None:
        self.config = config
        self.audit = audit
        self.authorize = authorize
        self.check = check
        self.side = side
        self.provider = provider
        self.called = False
        self.finished = False
        self.rejected = False
        self.lock = threading.Lock()
        self.secret = secrets.token_hex(32)
        self.call_id = "call_" + secrets.token_hex(8)

    def response(self, req: Json) -> bytes:
        with self.lock:
            if self.rejected or self.finished:
                raise PermissionError
            level = inspect_level(req.get("input", []))
            if level:
                record(self.audit, "blocked", "D" + str(level))
                self.rejected = True
                raise PermissionError
            self.check(req["tools"])
            if not self.called:
                self.called = True
                body = payload(self.config, self.side)
                key = self.authorize()
                record(self.audit, "request", "D0")
                result = self.provider(body, key)
                calls = result["choices"][0]["message"]["tool_calls"]
                if len(calls) != 1 or calls[0]["function"]["name"] != "prepare_job":
                    raise PermissionError
                args = json.loads(calls[0]["function"]["arguments"])
                if args != {"side": self.side}:
                    raise PermissionError
                item: Json = {
                    "type": "function_call",
                    "id": "fc_1",
                    "name": "prepare_job",
                    "namespace": "mcp__smartapp",
                    "arguments": json.dumps(args),
                    "call_id": self.call_id,
                }
            else:
                if not any(
                    v.get("type") == "function_call_output" and v.get("call_id") == self.call_id
                    for v in req["input"]
                ):
                    raise PermissionError
                item = {
                    "type": "message",
                    "id": "m_1",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "已核对查询范围。"}],
                }
                self.finished = True
            rid = "resp_" + secrets.token_hex(8)
            events = [
                ("response.created", {"response": {"id": rid}}),
                ("response.output_item.done", {"item": item}),
                ("response.completed", {"response": {"id": rid, "usage": None}}),
            ]
            return "".join(
                f"event: {name}\ndata: {json.dumps({'type': name, **data})}\n\n" for name, data in events
            ).encode()

    def listen(self) -> ThreadingHTTPServer:
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass

            def do_POST(self) -> None:
                if self.path != "/v1/responses" or not secrets.compare_digest(
                    self.headers.get("Authorization", "").encode(), ("Bearer " + bridge.secret).encode()
                ):
                    self.send_error(403)
                    return
                try:
                    size = int(self.headers["Content-Length"])
                    if not 0 < size <= 2**20:
                        raise ValueError
                    response = bridge.response(json.loads(self.rfile.read(size)))
                except (
                    KeyError,
                    TypeError,
                    IndexError,
                    ValueError,
                    RuntimeError,
                    OSError,
                    httpx.HTTPError,
                ):
                    bridge.rejected = True
                    record(bridge.audit, "rejected", "D0")
                    self.send_error(403)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(response)))
                self.end_headers()
                self.wfile.write(response)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        return server
