"""Replay the pinned T02 cases against a freshly installed Windows backend."""

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path

import httpx
from replay_flows import one, quality
from replay_pinned_samples import HASHES
from sa_spec.models import File, Json

CASES = HASHES["bench/nlu/m0-150.jsonl"]


def local(endpoint: str) -> str:
    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", endpoint)
    if not match or int(match[1]) > 65535:
        raise ValueError("本机验证地址无效")
    return endpoint


def environment(resources: Path, work: Path) -> dict[str, str]:
    root = os.environ.get("SYSTEMROOT", r"C:\Windows")
    return {
        "SYSTEMROOT": root,
        "WINDIR": root,
        "PATH": os.pathsep.join([root, str(Path(root) / "System32")]),
        "TEMP": str(work),
        "TMP": str(work),
        "USERPROFILE": str(work),
        "APPDATA": str(work),
        "LOCALAPPDATA": str(work),
        "SMARTAPP_DATA": str(work),
        "SMARTAPP_UI": str(resources / "dist"),
    }


class DesktopClient:
    def __init__(self, http: httpx.Client):
        self.http = http
        self.db = self

    def create(self) -> str:
        return str(self.http.post("/api/chats").raise_for_status().json()["id"])

    def submit(self, key: str, text: str, files: list[File]) -> None:
        self.http.post(
            f"/api/chats/{key}/say",
            json={"text": text, "files": [v.model_dump(exclude_none=True) for v in files]},
        ).raise_for_status()

    def state(self, key: str) -> Json:
        return dict(self.http.get(f"/api/chats/{key}").raise_for_status().json())


def measure(client: httpx.Client, cases: list[Json]) -> Json:
    app = DesktopClient(client)
    counts: Counter[str] = Counter()
    fields: Counter[str] = Counter()
    assumptions: Counter[str] = Counter()
    origins: Counter[str] = Counter()
    failed = []
    longest_ns = -1
    goal = ""
    for i, case in enumerate(cases, 1):
        start = time.perf_counter_ns()
        status = one(case, app, origins, fields, assumptions)
        elapsed = time.perf_counter_ns() - start
        if elapsed > longest_ns:
            longest_ns = elapsed
            expected = case["expect"]
            goal = "block" if expected["behavior"] == "block" else expected["goal"]
        counts[status] += 1
        if status not in ("completed", "blocked"):
            failed.append(i)
    scores = quality(len(cases), counts, origins, fields, assumptions)
    return {
        "total": len(cases),
        "completed": counts["completed"],
        "blocked": counts["blocked"],
        "failedLines": failed,
        "quality": scores,
        "timing": {"goal": goal, "slowestMs": round(longest_ns / 1_000_000)},
        "passed": scores["passed"] and not failed,
    }


def session(process: subprocess.Popen[bytes], cases: list[Json]) -> Json:
    if not process.stdin or not process.stdout:
        raise RuntimeError("未建立验证通道")
    token = secrets.token_urlsafe(48)
    process.stdin.write((token + "\n").encode())
    process.stdin.flush()
    # The child waits for stdin to close. Stop it before joining a blocked reader.
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        ready = pool.submit(process.stdout.readline, 128)
        address = local(ready.result(timeout=20).decode("ascii").rstrip("\r\n"))
    finally:
        pool.shutdown(wait=False)
    headers = {"Authorization": "Bearer " + token, "Origin": address}
    with httpx.Client(base_url=address, headers=headers, timeout=15, trust_env=False) as client:
        for _ in range(60):
            try:
                client.get("/api/chats").raise_for_status()
            except httpx.ConnectError:
                time.sleep(0.04)
            else:
                return measure(client, cases)
    raise RuntimeError("验证服务尚未就绪")


def run(resources: Path, path: Path) -> Json:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != CASES:
        raise ValueError("本次验证要求归档题目摘要一致")
    cases = [json.loads(line) for line in raw.decode("utf-8-sig").splitlines() if line.strip()]
    resources = resources.resolve()
    executable = resources / "backend/smartappd.exe"
    with tempfile.TemporaryDirectory(prefix="smartapp-trial-") as folder:
        work = Path(folder)
        with subprocess.Popen(
            [str(executable)],
            cwd=work,
            env=environment(resources, work),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ) as process:
            try:
                result = session(process, cases)
            finally:
                if process.stdin:
                    with suppress(BrokenPipeError):
                        process.stdin.close()
                try:
                    process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise
            if process.returncode != 0:
                raise RuntimeError("验证进程未正常关闭")
    return {"casesSha256": CASES, **result}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--resources", type=Path, required=True)
    cli.add_argument("--cases", type=Path, required=True)
    args = cli.parse_args()
    summary = run(args.resources, args.cases)
    print(json.dumps(summary))
    raise SystemExit(int(not summary["passed"]))
