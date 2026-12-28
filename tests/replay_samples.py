"""Convert the five external regression inputs to three isolated SmartApp projects."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import replay_coordinates
import replay_points
from sa_spec.models import Issue


def check_flows(file: Path, dest: Path) -> dict[str, int]:
    proc = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name("replay_flows.py")),
            str(file),
            "--project",
            str(dest),
        ],
        capture_output=True,
        check=False,
    )
    if proc.returncode:
        raise ValueError("flows")
    result = json.loads(proc.stdout)
    done = result["counts"].get("completed", 0)
    blocked = result["counts"].get("blocked", 0)
    if (
        result["failedLines"]
        or not result["total"]
        or result["total"] != result["reopened"]
        or result["total"] != done + blocked
    ):
        raise ValueError("reopened")
    return {"completed": done, "blocked": blocked, "reopened": result["reopened"]}


def rehearse(root: Path, dest: Path) -> dict[str, dict[str, int]]:
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    if dest.resolve().is_relative_to(root.resolve()):
        raise ValueError("destination")
    points = root / "examples/points"
    coords = root / "bench/coordinates/m0-12.jsonl"
    flows = root / "bench/nlu/m0-150.jsonl"
    paths = [points / name for name in ("parcels.geojson", "01-check-UTF8.csv", "02-ready-GB18030.csv")]
    raw = {p: p.read_bytes() for p in [*paths, coords, flows]}
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "projects"
        folder.mkdir()
        p = replay_points.rehearse(points, folder / "points.smartapp")
        c = replay_coordinates.rehearse(coords, folder / "coordinates.smartapp")
        result = {
            "points": {key: p[key] for key in ("badRows", "versions", "files")},
            "coordinates": {key: c[key] for key in ("accepted", "blocked", "matched")},
            "flows": check_flows(flows, folder / "flows.smartapp"),
        }
        if any(path.read_bytes() != original for path, original in raw.items()):
            raise ValueError("changed input")
        (folder / "report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        folder.rename(dest)
        return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(rehearse(args.root, args.destination)))
    except (OSError, ValueError, Issue, KeyError, TypeError):
        print(
            "External sample verification failed. Check inputs and choose a new output folder outside the archive.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
