"""Reproduce registered computations. No implicit project writes or file exports."""

import argparse
import base64
import json
import sys
from pathlib import Path

from sa_data.shp import SUFFIXES
from sa_spec.models import File, Issue, Json

from sa_tools.project import ProjectRef
from sa_tools.registry import COMMANDS, describe, execute, sample_files, validate


def run(args: argparse.Namespace) -> Json:
    if args.command not in COMMANDS:
        raise Issue("command")
    payload = json.loads(args.params)
    jobs = payload if isinstance(payload, list) else [payload]
    if not jobs or not all(isinstance(item, dict) for item in jobs):
        raise Issue("params")
    params = [validate(args.command, item).model_dump() for item in jobs]
    project_job = COMMANDS[args.command].project_handler is not None
    if project_job != bool(args.project) or project_job != bool(args.chat):
        raise Issue("project_scope")
    count = (
        0
        if project_job
        else 2
        if args.sample
        else sum(
            p.suffix.lower() in (".shp", ".geojson", ".json", ".csv", ".tif", ".tiff", ".gpkg")
            for p in args.input
        )
    )
    if args.site_columns is not None and (
        sum(p.suffix.lower() == ".csv" for p in args.input or []) != 1
        or args.command
        not in {"gis.buffer", "gis.near", "gis.buffer_projection", "data.check", "data.summary"}
        or args.xy_order
        or len(set(args.site_columns)) != 3
        or any(
            not field.strip() or not field.isprintable() or len(field) > 80
            for field in args.site_columns
        )
    ):
        raise Issue("params")
    if (args.gpkg_layer is not None or args.gpkg_id is not None) and (
        sum(p.suffix.lower() == ".gpkg" for p in args.input or []) != 1
        or args.command not in {"gis.buffer", "gis.near", "gis.buffer_projection", "rs.zonal"}
    ):
        raise Issue("params")
    archives = sum(p.suffix.lower() == ".zip" for p in args.input or [])
    if archives and args.dry_run:
        # Resolve neither member names nor counts when dry-running a path.
        return {
            "dryRun": True,
            "command": args.command,
            "params": params,
            "inputs": None,
            "archives": archives,
        }
    if not archives and count not in COMMANDS[args.command].counts:
        raise Issue("files")
    if args.dry_run:
        return {"dryRun": True, "command": args.command, "params": params, "inputs": count}
    if project_job:
        target = ProjectRef(args.project / "project.db", args.chat)
        results = [execute(args.command, item, [], workspace=target).model_dump() for item in params]
        return {"command": args.command, "results": results}
    files = []
    if args.sample:
        files = sample_files()
    else:
        for path in args.input:
            if not path.is_file():
                raise Issue("files")
            if path.suffix.lower() in (".csv", ".zip"):
                files.append(
                    File(
                        name=path.name,
                        content=base64.b64encode(path.read_bytes()).decode(),
                        codec=args.encoding,
                        source_epsg=args.source_epsg,
                        xy_order=args.xy_order,
                        site_key=args.site_columns[0]
                        if args.site_columns and path.suffix.lower() == ".csv"
                        else None,
                        site_east=args.site_columns[1]
                        if args.site_columns and path.suffix.lower() == ".csv"
                        else None,
                        site_north=args.site_columns[2]
                        if args.site_columns and path.suffix.lower() == ".csv"
                        else None,
                    )
                )
                continue
            if path.suffix.lower() in SUFFIXES or path.suffix.lower() in (".tif", ".tiff", ".gpkg"):
                files.append(
                    File(
                        name=path.name,
                        content=base64.b64encode(path.read_bytes()).decode(),
                        codec=args.encoding if path.suffix.lower() == ".shp" else None,
                        gpkg_layer=args.gpkg_layer if path.suffix.lower() == ".gpkg" else None,
                        gpkg_id=args.gpkg_id if path.suffix.lower() == ".gpkg" else None,
                    )
                )
                continue
            if path.suffix.lower() not in (".geojson", ".json"):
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
    job.add_argument("--site-columns", nargs=3, metavar=("ID", "E", "N"))
    job.add_argument("--gpkg-layer")
    job.add_argument("--gpkg-id")
    job.add_argument("--encoding", choices=["utf-8", "gbk", "gb18030"])
    job.add_argument("--source-epsg", type=int)
    job.add_argument("--xy-order", choices=["EN", "NE"])
    job.add_argument("--dry-run", action="store_true")
    sources = job.add_mutually_exclusive_group(required=True)
    job.add_argument("--chat")
    sources.add_argument("--project", type=Path)
    sources.add_argument("--input", type=Path, nargs="+", action="extend")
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
