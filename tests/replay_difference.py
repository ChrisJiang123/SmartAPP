"""Validate actual parcel differences using pinned original cases and a separate reader."""

import argparse
import ast
import base64
import hashlib
import os
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest
from replay_professional import DIGESTS, select
from sa_agent.intent import parse
from sa_spec.models import File, Json
from sa_tools.registry import execute

from tools.replay_migrated import REVISION

HASHES = {
    "tests/test_uncovered.py": "f542f9727e492210297ab89d0855558daf408b273d58e45ae1c5059e71ad743c",
    "smartgis/formats.py": DIGESTS["smartgis/formats.py"],
}


@dataclass(frozen=True)
class Request:
    text: str


def compile_plan(request: Request) -> Json:
    # Only exceptions from parse count as refusals in the original tests.
    plan = parse(request.text, None, True)
    assert plan.action == "buffer"
    return {
        "values": plan.query,
        "specification": {"suggested_sites_format": plan.query.get("sites_format")},
    }


def analyze(
    files: dict[str, bytes], params: Json, *, export_uncovered: bool, sites_format: str = "geojson"
) -> tuple[Json, dict[str, bytes]]:
    if not export_uncovered or sites_format not in ("geojson", "csv"):
        raise ValueError("export")
    if sites_format == "csv":
        # The original geographic example has an explicit x=114, y=30 in degrees.
        site = File(name="学校.csv", content=base64.b64encode(files["sites"]).decode(), xy_order="EN")
    else:
        site = File(name="学校.geojson", content=files["sites"].decode("utf8"))
    inputs = [site, File(name="地块.geojson", content=files["parcels"].decode("utf8"))]
    query = {"title": "地块差集", "unit": "m", "side": "all", **params, "export_uncovered": True}
    response = execute("gis.buffer", query, inputs)
    assert not response.error and not response.choice, response.error
    data = response.result
    stats = {
        "uncovered_parcel_count": data["uncoveredCount"],
        "uncovered_m2": data["remaining"],
        "parcel_area_m2": data["area"],
    }
    rows = [[row["id"], round(row["remaining"], 4)] for row in data["rows"]]
    return {"statistics": stats, "rows": rows, "quality": response.notices}, {
        "uncovered.gpkg": base64.b64decode(data["geopackage"], validate=True)
    }


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    original = sources["tests/test_uncovered.py"]
    names = (
        "test_ambiguous_or_unimplemented_export_is_blocked",
        "test_difference_geometry_and_empty_layer",
        "test_geographic_input_uses_metric_output",
    )
    lines = original.splitlines(keepends=True)
    tests = {}
    for node in ast.parse(original).body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            tests[node.name] = "".join(lines[start - 1 : node.end_lineno])
    return "\n\n".join(
        [
            "from __future__ import annotations",
            original[: original.index("from smartgis")],
            """from types import SimpleNamespace
from sa_spec.models import Issue as Problem
from replay_difference import Request, compile_plan, analyze
vector = SimpleNamespace(analyze=analyze)

def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
""",
            *select(sources["smartgis/formats.py"], ("geojson",)),
            *select(original, ("PARAMS", "FILENAME", "CENTER", "layer", "read_layer")),
            *(tests[n] for n in names),
        ]
    )


def run(archive: Path) -> int:
    def read(path: str) -> bytes:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(archive), "cat-file", "blob", f"{REVISION}:{path}"]
        )

    source = prepare(read)
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    with tempfile.TemporaryDirectory(prefix="smartapp-difference-") as folder:
        script = Path(folder) / "test_archive_difference.py"
        script.write_text(source, encoding="utf8")
        return int(
            pytest.main(["-q", "--noconftest", "-p", "no:cacheprovider", "--tb=short", str(script)])
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
