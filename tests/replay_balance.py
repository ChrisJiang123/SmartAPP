"""Replay archived area comparisons through a chat and its reopened versioned package."""

import argparse
import base64
import csv
import hashlib
import io
import os
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from zipfile import ZipFile

import pytest
from replay_professional import DIGESTS, select
from sa_agent.work import Service
from sa_spec.models import File, Json
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_lineage import run as say

from tools.replay_migrated import REVISION

HASHES = {
    "tests/test_buffer_balance.py": "9eb389a48973a380ab657e26ed3a8340d733f1a87e7da9988fc8506e70bc568d",
    "smartgis/formats.py": DIGESTS["smartgis/formats.py"],
    "smartgis/vector.py": DIGESTS["smartgis/vector.py"],
}


def verify_table(rows: list[Json], content: bytes) -> list[list[object]]:
    reader = csv.reader(io.StringIO(content.decode("utf-8-sig")))
    assert next(reader) == ["parcel_id", "area_m2", "covered_m2", "percent", "uncovered_m2"]
    preview: list[list[object]] = []
    for row, cells in zip(rows, reader, strict=True):
        key, area, hit, percent, rest = cells
        values = [
            row["id"],
            round(row["area"], 4),
            round(row["covered"], 4),
            round(min(row["covered"] / row["area"], 1) * 100, 3),
            round(row["remaining"], 4),
        ]
        assert [key, float(area), float(hit), float(percent), float(rest)] == values
        if len(preview) < 100:
            preview.append(values)
    return preview


def analyze(
    files: dict[str, bytes], params: Json, message: str | None = None
) -> tuple[Json, dict[str, bytes]]:
    items = [
        File(name=title + ".geojson", content=files[key].decode("utf8"))
        for key, title in [("sites", "学校"), ("parcels", "地块")]
    ]
    if message is None:
        message = ("学校周边{radius}米缓冲，源 EPSG:{source}，计算投影 EPSG:{epsg}").format(**params)
    with tempfile.TemporaryDirectory(prefix="smartapp-area-") as folder:
        path = Path(folder) / "面积核对.smartapp"
        app = Service(Project(path))
        key = app.db.create()
        state = say(app, key, message, items)
        data = state["current"]
        assert data and data["version"] == 1 and data["analysis"] == "buffer"
        assert data["crs"] == params["epsg"] and data["query"]["radius"] == params["radius"]
        reopened = Service(Project(path))
        assert reopened.state(key)["current"] == data
        reply = execute(
            "gis.buffer_archive", {"version": 1}, [], workspace=ProjectRef(reopened.db.path, key)
        )
        assert not reply.error, reply.error
        with ZipFile(io.BytesIO(base64.b64decode(reply.result["archive"], validate=True))) as package:
            outputs = {name: package.read(name) for name in package.namelist()}
    preview = verify_table(data["rows"], outputs["parcels.csv"])
    stats = {
        "union_m2": data["zoneArea"],
        "area_m2": data["covered"],
        "parcel_area_m2": data["area"],
        "uncovered_m2": data["remaining"],
        "outside_parcels_m2": data["outside"],
        "count": data["count"],
    }
    return {"statistics": stats, "rows": preview, "row_count": len(data["rows"])}, outputs


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    original = sources["tests/test_buffer_balance.py"]
    # The last test requires the old store and plan ID. Check its numerical
    # sample separately through the actual chat request, not the old planner.
    return "\n\n".join(
        [
            "from __future__ import annotations",
            original[: original.index("from smartgis")],
            """from types import SimpleNamespace
import shapely as sh
from replay_balance import analyze as run_balance

def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
""",
            *select(sources["smartgis/formats.py"], ("geojson",)),
            "formats=SimpleNamespace(geojson=geojson)",
            *select(sources["smartgis/vector.py"], ("SAMPLE_SITES", "sample")),
            "vector=SimpleNamespace(analyze=run_balance)",
            original[
                original.index("PARAMS =") : original.index("def test_area_balance_is_reproducible")
            ],
            """def test_sample_goal_and_download():
    result, outputs = run_balance(sample(), dict(PARAMS, radius=300), GOAL)
    stats = result["statistics"]
    assert stats["parcel_area_m2"] == 1250000
    assert stats["area_m2"] + stats["uncovered_m2"] == pytest.approx(1250000)
    assert stats["outside_parcels_m2"] == 0
    assert result["row_count"] == 20
    assert {"coverage.gpkg", "parcels.csv"} <= outputs.keys()
""",
        ]
    )


def run(archive: Path) -> int:
    def read(path: str) -> bytes:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(archive), "cat-file", "blob", f"{REVISION}:{path}"]
        )

    source = prepare(read)
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    with tempfile.TemporaryDirectory(prefix="smartapp-balance-") as folder:
        script = Path(folder) / "test_archive_balance.py"
        script.write_text(source, encoding="utf8")
        return int(
            pytest.main(["-q", "--noconftest", "-p", "no:cacheprovider", "--tb=short", str(script)])
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
