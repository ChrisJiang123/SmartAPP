"""Measure the current checkout from fresh interpreters and check output equivalence."""

import argparse
import hashlib
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path


def cases():
    query = {"title": "示例", "radius": 500, "unit": "m", "side": "all"}
    prefix = ["run", "gis.buffer", "--sample", "--params"]
    return {
        "help": ["run", "--help"],
        "list": ["list"],
        "describe": ["describe", "rs.change"],
        "batch": [*prefix, json.dumps([query, query | {"radius": 300}]), "--dry-run"],
        "invalid": [*prefix, json.dumps([query, {}]), "--dry-run"],
        "sample": [*prefix, json.dumps(query)],
    }


def check(label, proc):
    if proc.stderr or proc.returncode != int(label == "invalid"):
        raise ValueError(f"命令运行异常 {label}")
    if label == "help":
        if b"--params" not in proc.stdout:
            raise ValueError(label)
    else:
        value = json.loads(proc.stdout)
        if label == "invalid" and value != {"error": "params"}:
            raise ValueError(label)
        if label == "sample" and (len(value["results"]) != 1 or value["results"][0]["error"]):
            raise ValueError(label)
        if label == "batch" and (not value["dryRun"] or len(value["params"]) != 2):
            raise ValueError(label)
        if label == "list" and "gis.buffer" not in value["commands"]:
            raise ValueError(label)
        if label == "describe" and value["id"] != "rs.change":
            raise ValueError(label)
    return hashlib.sha256(proc.stdout).hexdigest()


def measure(repeat):
    if repeat < 1:
        raise ValueError("请至少运行一轮")
    root = Path.cwd()
    env = os.environ | {"PYTHONPATH": str(root / "core"), "PYTHONUTF8": "1"}
    report = {}
    for label, args in cases().items():
        command = [sys.executable, "-m", "sa_tools.cli", *args]
        durations = []
        outputs = set()
        for _ in range(repeat):
            start = time.perf_counter_ns()
            proc = subprocess.run(command, cwd=root, env=env, capture_output=True, check=False)
            durations.append((time.perf_counter_ns() - start) / 1e6)
            outputs.add(check(label, proc))
        if len(outputs) != 1:
            raise ValueError(f"同一输入的结果有变化 {label}")
        report[label] = {
            "command": args,
            "output": outputs.pop(),
            "status": proc.returncode,
            "repeat": repeat,
            "medianMs": statistics.median(durations),
            "minMs": min(durations),
            "maxMs": max(durations),
        }
    return report


def verify(earlier, later):
    if not earlier or earlier.keys() != later.keys():
        raise ValueError("计时题目有变化")
    for label, left in earlier.items():
        if any(left.get(k) != later[label][k] for k in ("command", "output", "status", "repeat")):
            raise ValueError(f"命令、次数、退出状态或结果有变化 {label}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    report = measure(args.repeat)
    if args.compare:
        verify(json.loads(args.compare.read_text("utf-8-sig")), report)
    print(json.dumps(report, indent=2))
