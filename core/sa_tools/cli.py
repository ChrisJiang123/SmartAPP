"""Reproduce registered computations. No implicit project writes or file exports."""

import argparse
import json
import sys
from pathlib import Path

from sa_spec.models import File, Issue, Json

from sa_tools.registry import COMMANDS, describe, execute, sample_files, validate


def run(args: argparse.Namespace) -> Json:
    if args.command not in COMMANDS:
        raise Issue("command")
    payload = json.loads(args.params)
    jobs = payload if isinstance(payload, list) else [payload]
    if not jobs or not all(isinstance(item, dict) for item in jobs):
        raise Issue("params")
    params = [validate(args.command, item).model_dump() for item in jobs]
    count = 2 if args.sample else len(args.input)
    if count not in (1, 2) or COMMANDS[args.command].modifies and count != 2:
        raise Issue("files")
    if args.dry_run:
        return {"dryRun": True, "command": args.command, "params": params, "inputs": count}
    files = []
    if args.sample:
        files = sample_files()
    else:
        for path in args.input:
            if path.suffix.lower() not in (".geojson", ".json") or not path.is_file():
                raise Issue("files")
            files.append(File(name=path.name, content=path.read_bytes().decode("utf-8")))
    results = [execute(args.command, item, files).model_dump() for item in params]
    return {"command": args.command, "results": results}


def main() -> int:
    cli = argparse.ArgumentParser(prog="smartapp")
    sub = cli.add_subparsers(dest="action", required=True)
    sub.add_parser("list")
    sub.add_parser("describe").add_argument("command")
    job = sub.add_parser("run")
    job.add_argument("command")
    job.add_argument("--params", required=True)
    job.add_argument("--dry-run", action="store_true")
    sources = job.add_mutually_exclusive_group(required=True)
    sources.add_argument("--input", type=Path, nargs="+")
    sources.add_argument("--sample", action="store_true")
    args = cli.parse_args()
    try:
        if args.action == "list":
            response: Json = {"commands": list(COMMANDS)}
        elif args.action == "describe":
            if args.command not in COMMANDS:
                raise Issue("command")
            response = describe(args.command)
        else:
            response = run(args)
    except Issue as exc:
        response = {"error": str(exc)}
    except (UnicodeError, OSError):
        response = {"error": "files"}
    except (ValueError, RecursionError):
        response = {"error": "params"}
    sys.stdout.buffer.write(
        (json.dumps(response, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    )
    return 1 if response.get("error") or any(r["error"] for r in response.get("results", [])) else 0


if __name__ == "__main__":
    raise SystemExit(main())
