"""Replay original, digest-checked sample inputs in disposable local projects."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from replay_samples import rehearse

from tools.replay_migrated import REVISION

HASHES = {
    "bench/coordinates/m0-12.jsonl": "65bc39b0a0038505f85c788cc962a3f95bb2ce4cca316c30e16ba696ea565dc4",
    "bench/nlu/m0-150.jsonl": "7496c83b0aa28b49d54bddf966a0b7870e74795a28e8d2222204f39942db2188",
    "examples/points/01-check-UTF8.csv": "241ddb9a461b0260864c1ae6cbc7f0f6d8e7fb9fb1173d154cf62d1ddf8918b9",
    "examples/points/02-ready-GB18030.csv": "b2330a39f7f4dec6973cd425c4bb5cef7e6d6134037e2c16477e46eea4986bb3",
    "examples/points/parcels.geojson": "1a5f778a3da4eaf1818978ffa4a7fd4d6521b359bccc4c885c40500d4a48fc47",
}
EXPECTED = {
    "points": {"badRows": 2, "versions": 1, "files": 2},
    "coordinates": {"accepted": 12, "blocked": 12, "matched": 12},
    "flows": {"completed": 120, "blocked": 30, "reopened": 150},
}


def replay(read: Callable[[str], bytes]) -> dict[str, dict[str, int]]:
    files = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        files[name] = raw
    with tempfile.TemporaryDirectory(prefix="smartapp-samples-") as tmp:
        root = Path(tmp) / "inputs"
        dest = Path(tmp) / "projects"
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        summary = rehearse(root, dest)
        if any((root / name).read_bytes() != raw for name, raw in files.items()):
            raise ValueError("归档样例副本有变化")
        if summary != EXPECTED or json.loads((dest / "report.json").read_text("utf8")) != EXPECTED:
            raise ValueError("归档复核结果与预期不一致")
        return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    args = cli.parse_args()

    def read_blob(name: str) -> bytes:
        return subprocess.check_output(
            [
                "git",
                "--no-replace-objects",
                "-C",
                str(args.archive),
                "cat-file",
                "blob",
                f"{REVISION}:{name}",
            ]
        )

    print(json.dumps(replay(read_blob)))
