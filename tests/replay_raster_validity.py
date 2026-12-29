"""Read current changes, parcel partitions and masks with five pinned original tests."""

import argparse
import hashlib
from collections.abc import Callable
from pathlib import Path

from replay_change import run as run_tests
from replay_professional import DIGESTS, select

HASHES = {
    "tests/test_raster_validity.py": "6216d8ead1e6af839cae07510843b53f1fd3d8336b6fdd019a03e575a5e8a0a2",
    "smartgis/formats.py": DIGESTS["smartgis/formats.py"],
    "smartgis/raster.py": DIGESTS["smartgis/raster.py"],
}


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    original = sources["tests/test_raster_validity.py"]
    return "\n\n".join(
        [
            "from __future__ import annotations",
            original[: original.index("from smartgis")],
            """from types import SimpleNamespace
from replay_change import analyze, Problem, ParcelLayer

def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
""",
            *select(sources["smartgis/formats.py"], ("geojson",)),
            *select(sources["smartgis/raster.py"], ("encode",)),
            "raster=SimpleNamespace(analyze=analyze,encode=encode)",
            original[original.index("def masked_grid") : original.index("def test_sample_manifest")],
            original[original.index("def test_disjoint") :],
        ]
    )


def run(archive: Path) -> int:
    return run_tests(archive, prepare)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
