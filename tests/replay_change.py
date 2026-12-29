"""Run the archive's threshold, mask and validity tests through current commands."""

import argparse
import base64
import csv
import hashlib
import io
import os
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest
from replay_professional import DIGESTS, select
from sa_data.pixel_table import change_partition
from sa_spec import zh
from sa_spec.models import File, Issue, Json
from sa_tools.registry import execute

from tools.replay_migrated import REVISION

HASHES = {
    "tests/test_change_contract.py": "dae69f080707bc0ffdde5ef348d2462e4e91a6ebd872f8c99a7f69b9d5968e54",
    "smartgis/raster.py": DIGESTS["smartgis/raster.py"],
}


class Problem(ValueError):
    """Translate only the command's error or the validity check's refusal."""


def validity(counts: np.ndarray, total: int, valid: int, pixel_area: float) -> Json:
    try:
        data = change_partition(counts.tolist(), total, valid, pixel_area)
    except Issue as exc:
        raise Problem(zh.ERRORS[str(exc)]) from exc
    return {**data, "classes": data["rows"]}


@dataclass(frozen=True)
class ParcelLayer:
    raw: bytes
    source: int

    @property
    def geojson(self) -> bytes:
        return self.raw


def analyze(
    files: dict[str, bytes], params: Json, *, parcels: ParcelLayer | None = None
) -> tuple[Json, dict[str, bytes]]:
    images = [
        File(name=key + ".tif", content=base64.b64encode(files[key]).decode())
        for key in ("before", "after")
    ]
    if parcels is None:
        reply = execute("rs.change", params, images)
    else:
        layer = File(name="地块.geojson", content=parcels.raw.decode("utf8"))
        reply = execute("rs.zonal", {**params, "source": parcels.source}, [*images, layer])
    if reply.error:
        raise Problem(reply.notices[0] if reply.notices else zh.ERRORS[reply.error])
    assert not reply.choice and reply.result.get("archive")
    data = reply.result
    with ZipFile(io.BytesIO(base64.b64decode(data["archive"], validate=True))) as z:
        outputs = {name: z.read(name) for name in z.namelist()}
    rows = list(csv.DictReader(io.StringIO(outputs["pixels.csv"].decode("utf-8-sig"))))
    stats = {
        **data["stats"],
        "area_m2": data["stats"]["area"],
        "band_unit": data["unit"],
        "nodata": data["validity"]["nodata"],
        "validity": {**data["validity"], "classes": data["validity"]["rows"]},
    }
    if parcels is not None:
        stats["zonal"] = {
            "parcels": [
                {
                    **row,
                    "before_only_invalid": row["beforeInvalid"],
                    "after_only_invalid": row["afterInvalid"],
                    "both_invalid": row["bothInvalid"],
                    "changed_area_m2": row["area"],
                    "changed_percent": row["changedPercent"],
                }
                for row in data["zonal"]["rows"]
            ]
        }
    return {
        "statistics": stats,
        "metrics": data["metrics"],
        "quality": reply.notices,
        "zone_records": data.get("zonal"),
        "rows": [[r["class"], int(r["pixels"]), float(r["area_m2"])] for r in rows],
    }, outputs


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    original = sources["tests/test_change_contract.py"]
    return "\n\n".join(
        [
            "from __future__ import annotations",
            original[: original.index("from smartgis")],
            """from contextlib import contextmanager, ExitStack
from types import SimpleNamespace
from replay_change import analyze, validity, Problem

@contextmanager
def open_grids(*images):
    with ExitStack() as stack:
        sources=[stack.enter_context(MemoryFile(raw)) for raw in images]
        yield tuple(stack.enter_context(mem.open()) for mem in sources)

geotiff=SimpleNamespace(open_grids=open_grids)
""",
            *select(sources["smartgis/raster.py"], ("encode",)),
            "raster=SimpleNamespace(analyze=analyze,encode=encode,_validity=validity)",
            original[original.index("def image(") :],
        ]
    )


def run(archive: Path, builder: Callable[[Callable[[str], bytes]], str] = prepare) -> int:
    def read(path: str) -> bytes:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(archive), "cat-file", "blob", f"{REVISION}:{path}"]
        )

    source = builder(read)
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    with tempfile.TemporaryDirectory(prefix="smartapp-change-") as folder:
        script = Path(folder) / "test_archive_change.py"
        script.write_text(source, encoding="utf8")
        return int(
            pytest.main(["-q", "--noconftest", "-p", "no:cacheprovider", "--tb=short", str(script)])
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
