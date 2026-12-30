"""Replay archived EPSG guide cases with actual inspected layer bounds."""

import argparse
import ast
import base64
import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from replay_change import run as run_tests
from replay_registered import prepare as registered_checks
from sa_crs import guide
from sa_spec.models import File, Json
from sa_tools.registry import execute

PATH = "tests/test_projection_guide.py"
DIGEST = "05b4371363acf522211bd528ce0e22d7b0f8446d3f130b15bd67caa02094198a"


def inspect(
    raw: bytes, field: str = "sites", *, source: int = 4490, radius: float = 100, epsg: int | None = None
) -> Json:
    parcel = field == "parcels"
    if parcel:
        file = File(name="地块.geojson", content=raw.decode())
        embedded = "crs" in json.loads(raw)
    else:
        file = File(name="点表.csv", content=base64.b64encode(raw).decode(), xy_order="EN")
        embedded = False
    reply = execute("data.parcel_check" if parcel else "data.check", {"source": source}, [file])
    if reply.error or reply.result.get("issues"):
        raise ValueError(reply.error or reply.result["issues"][0])
    (layer,) = reply.result["layers"]
    assert layer["crs"] == source
    projection = guide.layer(
        {"source": source, "radius": radius},
        {"embedded": embedded, "geographic_bounds": layer["bounds"]},
        parcel,
    )
    return {"projection": projection}


def prepare(read: Callable[[str], bytes]) -> str:
    raw = read(PATH)
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError(f"归档摘要不符 {PATH}")
    source = raw.decode()
    lines = source.splitlines(keepends=True)
    names = {
        "points",
        "land",
        "_guide",
        "_candidate",
        "test_boundaries_padding_and_missing_registered_zone",
        "test_registered_bbox_overlap_never_widens_a_three_degree_strip",
        "test_registered_overlap_still_allows_a_site_wholly_inside_the_eastern_zone",
        "test_padding_applies_only_to_sites_and_uses_the_actual_radius",
        "test_bad_registration_never_becomes_a_cached_suggestion",
        "test_invalid_padding_never_uses_a_smaller_box",
        "test_invalid_metric_extent_cannot_be_repaired_by_padding",
        "test_registered_zone_and_datum",
    }
    parts = [
        """from __future__ import annotations
import math
import json
from types import SimpleNamespace
import pytest
from shapely.geometry import box,mapping
from replay_projection_guide import inspect
from sa_crs import guide as projection_guide
"""
    ]
    for node in ast.parse(source).body:
        if not isinstance(node, ast.FunctionDef) or node.name not in names:
            continue
        start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
        block = "".join(lines[start - 1 : node.end_lineno])
        if node.name == "test_registered_zone_and_datum":
            # Stop after the zone and label assertions. No plan approval ID in SmartApp.
            block = block[: block.index('    assert info["target"]')]
        parts.append(block)
        names.remove(node.name)
    if names:
        raise ValueError(sorted(names))
    parts.append(registered_checks(read))
    return "\n\n".join(parts)


def run(archive: Path) -> int:
    return run_tests(archive, prepare)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
