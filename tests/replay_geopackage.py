"""Check the archived GeoPackage directory cases against the registered catalog command."""

import argparse
import base64
import hashlib
from collections.abc import Callable
from pathlib import Path

from replay_change import run as run_tests
from replay_professional import DIGESTS, select
from sa_spec.models import File, Json
from sa_tools.registry import execute

HASHES = {
    "tests/test_geopackage.py": "607b7f1c82dfd4655758bef76a6456c17bdecd78080fe8378d603a4876cd2834",
    "smartgis/formats.py": DIGESTS["smartgis/formats.py"],
    "smartgis/vector.py": DIGESTS["smartgis/vector.py"],
}


class Problem(ValueError):
    pass


def inspect(raw: bytes, source: int) -> Json:
    file = File(name="目录.gpkg", content=base64.b64encode(raw).decode())
    reply = execute("data.gpkg_catalog", {"source": source}, [file])
    assert base64.b64decode(file.content) == raw
    if reply.error:
        assert reply.error == "gpkg_input" and reply.notices and not reply.result
        raise Problem(reply.notices[0])
    assert reply.outcome == "unchanged" and not reply.choice
    return dict(reply.result["catalog"])


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    original = sources["tests/test_geopackage.py"]
    # The old HTTP server test has no matching endpoint. The five directory
    # checks use the current command for reads and patch the real reader limits.
    cases = original[
        original.index("@pytest.fixture") : original.index("def test_studio_inspection_is_read_only(")
    ]
    return "\n\n".join(
        [
            """from __future__ import annotations
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pyogrio.raw
import pytest
import shapely as sh
from shapely.geometry import box,mapping
from sa_data import geopackage as active_reader
from replay_professional import vector_job
from replay_geopackage import inspect,Problem

geopackage=SimpleNamespace(inspect=inspect)
def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
""",
            *select(sources["smartgis/formats.py"], ("geojson",)),
            "formats=SimpleNamespace(geojson=geojson)",
            *select(sources["smartgis/vector.py"], ("SAMPLE_SITES", "sample")),
            "vector=SimpleNamespace(sample=sample,analyze=vector_job)",
            cases.replace("monkeypatch.setattr(geopackage,", "monkeypatch.setattr(active_reader,"),
        ]
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run_tests(cli.parse_args().archive, prepare))
