"""Read fixed backend test files and run them against current SmartApp modules."""

import argparse
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

REVISION = "e502060a96dbda1836e3df7ef52e7b789ce6cdc7"


class Suite(NamedTuple):
    digest: str
    old: str
    new: str


# These tests have matching public contracts. No adapters for arguments, answers or limits.
SUITES = {
    "test_core_projection.py": Suite(
        "09939babb7f5ac32158bd3c086fc4f4759ae14d9573443d08a594af830b877f6",
        "from core.sg_crs.projected import ",
        "from sa_crs.plane import ",
    ),
    "test_core_zones.py": Suite(
        "244208e1a47e7eecbc71845067de23499ef76b0816ef4c8070023fb860de5553",
        "from core.sg_crs.zones import ",
        "from sa_crs.zones import ",
    ),
    "test_crs_declarations.py": Suite(
        "d71f69d78692d574e65fc3c892ac5863764d8195b47f2ef61b29050c520c4c6f",
        "from smartgis import crs_roles as roles",
        "from sa_crs import roles",
    ),
    "test_json_fields.py": Suite(
        "63bb6cfe469a6804ccbfd012e7313ca1dbb0f49e2ffcb3f64fe750a5d94e247d",
        "from smartgis.plan_contract import ",
        "from sa_spec.settings import ",
    ),
    "test_band_labels.py": Suite(
        "12e1d2949d0d12973729082da15421214511b47b85a4942ca75355dce433d2c3",
        "from smartgis import band_labels",
        "from sa_data import band_labels",
    ),
}


def read_blob(archive: Path, name: str) -> bytes:
    return subprocess.check_output(
        [
            "git",
            "--no-replace-objects",
            "-C",
            str(archive),
            "cat-file",
            "blob",
            f"{REVISION}:tests/{name}",
        ]
    )


def redirect(suite: Suite, raw: bytes) -> bytes:
    if hashlib.sha256(raw).hexdigest() != suite.digest:
        raise ValueError("归档测试与盘点版本不符。")
    before = suite.old.encode()
    if before not in raw:
        raise ValueError("未找到预期的导入语句。")
    return raw.replace(before, suite.new.encode())


def run(archive: Path) -> int:
    prepared = {name: redirect(suite, read_blob(archive, name)) for name, suite in SUITES.items()}
    core = Path(__file__).resolve().parents[1] / "core"
    with tempfile.TemporaryDirectory(prefix="smartapp-tests-") as tmp:
        for name, body in prepared.items():
            (Path(tmp) / name).write_bytes(body)
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
        env.update(
            PYTHONPATH=str(core),
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONUTF8="1",
        )
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--noconftest", "-p", "no:cacheprovider", *prepared],
            cwd=tmp,
            env=env,
            check=False,
        ).returncode


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", required=True, type=Path, help="只读 Git 仓库目录")
    args = cli.parse_args()
    raise SystemExit(run(args.archive))
