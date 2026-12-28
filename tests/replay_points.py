"""Rehearse the archived CSV and parcel examples in a fresh local project."""

import argparse
import base64
import hashlib
import json
import tempfile
from pathlib import Path

from sa_agent.work import Service
from sa_spec.models import File, Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_lineage import run


def rehearse(folder: Path, destination: Path) -> dict:
    if destination.suffix != ".smartapp":
        raise ValueError("Expected a new .smartapp directory")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    paths = [folder / name for name in ("parcels.geojson", "01-check-UTF8.csv", "02-ready-GB18030.csv")]
    raw = [p.read_bytes() for p in paths]
    parcel = File(name=paths[0].name, content=raw[0].decode("utf-8"))
    invalid = File(name=paths[1].name, content=base64.b64encode(raw[1]).decode(), codec="utf-8")
    repaired = File(name=paths[2].name, content=base64.b64encode(raw[2]).decode(), codec="gb18030")
    # The source CRS comes from the archive's rehearsal description. The CSV
    # order and coordinates are never repaired or inferred from the parcel file.
    diagnosis = execute("data.check", {}, [invalid])
    if diagnosis.error != "csv_rows" or len(diagnosis.notices) != 2:
        raise Issue("csv_rows")
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        path = Path(staging) / "sample.smartapp"
        svc = Service(Project(path))
        key = svc.db.create()
        state = run(
            svc, key, "用 CSV 点表做 240 米缓冲区，与地块相交并统计覆盖面积。", [parcel, repaired]
        )
        if state["current"] or state["entries"][-1].get("choiceKind") != "source_epsg":
            raise Issue("csv_source")
        svc = Service(Project(path))
        current = run(svc, key, "EPSG:4547")["current"]
        if not current or current["crs"] != 4547 or current["analysis"] != "buffer":
            raise Issue("integrity")
        step = run(svc, key, "核对本次对话")["entries"][-1]
        audit = step.get("audit")
        if not audit or audit["files"] != 2 or audit["versions"] != 1 or audit["pending"]:
            raise Issue("integrity")
        sources = run(svc, key, "查看来源")["entries"][-1]["lineage"][0]["sources"]
        if [s["sha256"] for s in sources] != [hashlib.sha256(raw[i]).hexdigest() for i in (0, 2)]:
            raise Issue("integrity")
        if [p.read_bytes() for p in paths] != raw:
            raise Issue("integrity")
        summary = {
            "chat": key,
            "badRows": len(diagnosis.notices),
            "count": current["count"],
            "covered": current["covered"],
            **audit,
        }
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        path.rename(destination)
        return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("project", type=Path)
    args = parser.parse_args()
    print(json.dumps(rehearse(args.folder, args.project), indent=2))
