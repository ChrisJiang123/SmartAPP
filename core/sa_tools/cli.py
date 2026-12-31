"""Reproduce registered computations. No implicit project writes or file exports."""

from __future__ import annotations

import argparse
import base64
import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sa_spec.models import File, Json

    from sa_tools.project import ProjectRef


@contextmanager
def project_reader(path: Path, chat: str) -> Iterator[ProjectRef]:
    from sa_tools.project import ProjectRef
    from sa_tools.snapshot import copy_closed, has_journal

    # SQLite may create shared memory and an empty WAL even in read-only mode.
    # A live WAL must stay with its database. Only snapshot a closed project.
    if not path.is_file() or has_journal(path):
        yield ProjectRef(path, chat)
        return
    with TemporaryDirectory(prefix="smartapp-cli-") as folder:
        clone = Path(folder) / "project.db"
        copy_closed(path, clone, copyfile)
        yield ProjectRef(clone, chat)


def bind_input(files: list[File], suffix: str, fields: Json) -> None:
    from sa_spec.models import File, Issue

    # Resolve the unique target after expansion across all paths, never by ZIP order.
    matches = [i for i, f in enumerate(files) if f.name.lower().endswith(suffix)]
    if len(matches) != 1:
        raise Issue("params")
    index = matches[0]
    files[index] = File.model_validate(files[index].model_dump() | fields)


def run(args: argparse.Namespace) -> Json:
    from decimal import Decimal, InvalidOperation

    from sa_spec.models import BufferGuideQuery, ChangeQuery, File, Issue, Query
    from sa_spec.settings import unique_object

    from sa_tools.registry import COMMANDS, execute, sample_files, validate

    if args.command not in COMMANDS:
        raise Issue("command")
    # Rounding onto a pixel value, a parcel edge or a valid input boundary
    # can change the result before the command even sees the parameter.
    decimal_input = issubclass(COMMANDS[args.command].model, (ChangeQuery, Query, BufferGuideQuery))
    try:
        payload = json.loads(
            args.params, object_pairs_hook=unique_object, parse_float=Decimal if decimal_input else float
        )
    except InvalidOperation as exc:
        # The exponent itself can be outside the decimal implementation's range.
        raise Issue("params") from exc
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
    archives = sum(p.suffix.lower() == ".zip" for p in args.input or [])
    csv_count = sum(p.suffix.lower() == ".csv" for p in args.input or [])
    gpkg_count = sum(p.suffix.lower() == ".gpkg" for p in args.input or [])
    has_shp = any(p.suffix.lower() == ".shp" for p in args.input or [])
    if args.source_epsg is not None:
        from sa_crs.plane import vector_base

        vector_base(args.source_epsg)
    if not (csv_count or archives) and (
        args.source_epsg is not None or args.xy_order or (args.encoding and not has_shp)
    ):
        raise Issue("params")
    select_package = args.gpkg_layer is not None or args.gpkg_id is not None
    if args.site_columns is not None and (
        csv_count > 1
        or not (csv_count or archives)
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
    if select_package and (
        gpkg_count > 1
        or not (gpkg_count or archives)
        or any(
            v is not None and (not v.strip() or not v.isprintable() or len(v) > 256)
            for v in (args.gpkg_layer, args.gpkg_id)
        )
        or args.command
        not in {
            "gis.buffer",
            "gis.near",
            "gis.buffer_projection",
            "rs.zonal",
            "rs.check_pair",
            "data.parcel_check",
        }
    ):
        raise Issue("params")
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
        from sa_tools.project import ProjectRef

        path = args.project / "project.db"
        if COMMANDS[args.command].modifies:
            target = ProjectRef(path, args.chat)
            results = [execute(args.command, item, [], workspace=target).model_dump() for item in params]
        else:
            with project_reader(path, args.chat) as target:
                results = [
                    execute(args.command, item, [], workspace=target).model_dump() for item in params
                ]
        return {"command": args.command, "results": results}
    from sa_data.shp import SUFFIXES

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
                    )
                )
                continue
            if path.suffix.lower() in SUFFIXES or path.suffix.lower() in (".tif", ".tiff", ".gpkg"):
                files.append(
                    File(
                        name=path.name,
                        content=base64.b64encode(path.read_bytes()).decode(),
                        codec=args.encoding if path.suffix.lower() == ".shp" else None,
                    )
                )
                continue
            if path.suffix.lower() not in (".geojson", ".json"):
                raise Issue("files")
            files.append(File(name=path.name, content=path.read_bytes().decode("utf-8")))
    notices: list[str] = []
    if archives and (
        args.site_columns
        or select_package
        or args.xy_order
        or args.source_epsg is not None
        or args.encoding
    ):
        summary_only = args.command == "data.summary" or (
            args.command == "data.unpack" and any(item["summary_only"] for item in params)
        )
        original = files
        expanded = execute("data.unpack", {"summary_only": summary_only}, original)
        if expanded.error:
            return {"command": args.command, "results": [expanded.model_dump() for _ in params]}
        files = [File.model_validate(member) for member in expanded.result["files"]]
        if not any(f.name.lower().endswith(".csv") for f in files) and (
            args.xy_order
            or args.source_epsg is not None
            or (args.encoding and not any(f.name.lower().endswith(".shp") for f in files))
        ):
            raise Issue("params")
        if args.command == "data.unpack":
            # Validate the options once, but keep each job's ordering policy.
            reports = {summary_only: expanded}
            for item in params:
                mode = item["summary_only"]
                if mode not in reports:
                    reports[mode] = execute("data.unpack", item, original)
            return {
                "command": args.command,
                "results": [reports[item["summary_only"]].model_dump() for item in params],
            }
        notices = expanded.notices
    if args.site_columns:
        key, east, north = args.site_columns
        bind_input(files, ".csv", {"site_key": key, "site_east": east, "site_north": north})
    if select_package:
        bind_input(files, ".gpkg", {"gpkg_layer": args.gpkg_layer, "gpkg_id": args.gpkg_id})
    results = []
    for item in params:
        report = execute(args.command, item, files)
        report.notices.extend(notices)
        results.append(report.model_dump())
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

    # argparse can display help before loading the schemas or command implementations.
    from sa_spec.models import DetailedIssue, Issue

    from sa_tools.registry import COMMANDS, describe

    try:
        if args.action == "list":
            response: Json = {"commands": list(COMMANDS)}
        elif args.action == "describe":
            if args.command not in COMMANDS:
                raise Issue("command")
            response = describe(args.command)
        else:
            response = run(args)
    except DetailedIssue as exc:
        response = {"error": str(exc), "notices": [exc.notice]}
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
