"""在开发环境复核归档中的算法、测试、对话和清单。每项在独立进程运行。"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_CHECKS = (
    "tools/check_backend_tests.py",
    "tools/replay_migrated.py",
    "tools/replay_parameters.py",
    "tests/replay_questions.py",
    "tests/replay_professional.py",
    "tests/replay_plane.py",
    "tests/replay_projection_guide.py",
    "tests/replay_point_table.py",
    "tests/replay_survey_table.py",
    "tests/replay_balance.py",
    "tests/replay_difference.py",
    "tests/replay_band_guide.py",
    "tests/replay_index.py",
    "tests/replay_raster_validity.py",
    "tests/replay_pair.py",
    "tests/replay_change.py",
    "tests/replay_zonal.py",
    "tests/replay_vector_geometry.py",
    "tests/replay_geopackage.py",
)


def jobs(archive: Path) -> dict[str, list[str]]:
    plan = {script: [script, "--archive", str(archive)] for script in ARCHIVE_CHECKS}
    plan["inventory"] = ["tools/check_inventory_calls.py"]
    plan["dialogues"] = [
        "-m",
        "pytest",
        "-q",
        "tests/test_inventory_dialogues.py",
        "tests/test_command_equivalence.py",
    ]
    return plan


def environment() -> dict[str, str]:
    env = os.environ.copy()
    # Assertion-based comparisons must not inherit -O or a developer's test filter.
    for key in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTHONOPTIMIZE"):
        env.pop(key, None)
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    search = [str(ROOT / "core"), str(ROOT)]
    search.extend(str(Path(p).resolve()) for p in env.get("PYTHONPATH", "").split(os.pathsep) if p)
    env["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(search))
    return env


def main(argv: list[str] | None = None) -> int:
    from tools.replay_migrated import REVISION

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True, help="只读 Git 仓库目录")
    cli.add_argument(
        "--require-contact-parity", action="store_true", help="相邻地块判断与归档有差异即失败"
    )
    options = cli.parse_args(argv)
    archive = options.archive.resolve()
    if not archive.is_dir():
        cli.error("找不到归档目录。")
    env = environment()
    checks = []
    for name, args in jobs(archive).items():
        if name == "tests/replay_vector_geometry.py" and options.require_contact_parity:
            args.append("--require-contact-parity")
        print(f"正在复核 {name}", file=sys.stderr, flush=True)
        code: int | None
        try:
            # Avoid collecting unrelated temporary paths that other programs
            # create and remove while pytest discovers the archived fixtures.
            with tempfile.TemporaryDirectory(prefix="smartapp-check-") as tmp:
                child = env | {"TMPDIR": tmp, "TEMP": tmp, "TMP": tmp}
                process = subprocess.run(
                    [sys.executable, "-B", *args], cwd=ROOT, env=child, check=False, stdout=sys.stderr
                )
                code = process.returncode
        except OSError as exc:
            print(f"{name} 启动失败，系统错误号 {exc.errno}", file=sys.stderr)
            code = None
        checks.append({"name": name, "exitCode": code})
    passed = all(entry["exitCode"] == 0 for entry in checks)
    # stdout is the machine-readable receipt. Paths and logs stay out of it.
    print(
        json.dumps(
            {
                "revision": REVISION,
                "checks": checks,
                "passed": passed,
                "contactParityRequired": options.require_contact_parity,
                "contactReview": {"document": "docs/questions.md", "question": 7},
            },
            indent=2,
        )
    )
    return int(not passed)


if __name__ == "__main__":
    if not __package__:
        sys.path.insert(0, str(ROOT))
    raise SystemExit(main())
