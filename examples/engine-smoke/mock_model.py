"""假的大模型服务，只实现 Responses 协议里用得到的部分。换成真实 GLM 时用 sa_gateway 代替它。"""
import http.server
import json
from typing import Any

REQUESTS: list[dict[str, Any]] = []


def _find_tool(tools: list[dict[str, Any]], name: str) -> dict[str, str]:
    for tool in tools:
        if tool.get("type") == "namespace":
            for inner in tool.get("tools", []):
                if inner["name"] == name:
                    return {"name": name, "namespace": tool["name"]}
        elif tool.get("name") == name:
            return {"name": name}
    return {"name": "missing"}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args: Any) -> None:
        pass

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        REQUESTS.append(body)
        items = body.get("input", [])
        last_user = json.dumps([i for i in items if i.get("role") == "user"][-1:], ensure_ascii=False)
        has_result = any(i.get("type") == "function_call_output" for i in items)
        if has_result and "再来一次" not in last_user:
            item = {"type": "message", "id": "m1", "role": "assistant",
                    "content": [{"type": "output_text", "text": "图出好了，查了 27 项都没问题。"}]}
        else:
            item = {"type": "function_call", "id": "f1", "call_id": f"c{len(REQUESTS)}",
                    "arguments": json.dumps({"recipe": "SUR-W01", "scale": 500}),
                    **_find_tool(body.get("tools", []), "run_job")}
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        usage = {"input_tokens": 1, "input_tokens_details": None, "output_tokens": 1, "output_tokens_details": None, "total_tokens": 2}
        for name, data in (("response.created", {"response": {"id": "r"}}),
                           ("response.output_item.done", {"item": item}),
                           ("response.completed", {"response": {"id": "r", "usage": usage}})):
            self.wfile.write(f"event: {name}\ndata: {json.dumps({'type': name, **data})}\n\n".encode())
            self.wfile.flush()


def start() -> tuple[http.server.ThreadingHTTPServer, str]:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    return server, f"http://127.0.0.1:{server.server_address[1]}/v1"
