"""Cross-platform targets shared by Make and Windows."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
os.environ.update(PYTHONPATH=os.pathsep.join([str(ROOT / "core"), str(ROOT)]), PYTHONUTF8="1")
BIN = ROOT / ".venv" / ("Scripts" if os.name == "nt" else "bin")
os.environ["PATH"] = str(BIN) + os.pathsep + os.environ["PATH"]


def run(*args: str) -> None:
    print(">", *args, flush=True)
    subprocess.run([shutil.which(args[0]) or args[0], *args[1:]], check=True)


if __name__ == "__main__":
    target, task, pack = (sys.argv[1:] + ["", "", ""])[:3]
    if target == "replay-samples":
        sys.exit(subprocess.call([sys.executable, "tests/replay_samples.py", *sys.argv[2:]]))
    if target == "replay-coordinates":
        sys.exit(subprocess.call([sys.executable, "tests/replay_coordinates.py", *sys.argv[2:]]))
    if target == "replay-points":
        sys.exit(subprocess.call([sys.executable, "tests/replay_points.py", *sys.argv[2:]]))
    if target == "replay-flows":
        sys.exit(subprocess.call([sys.executable, "tests/replay_flows.py", *sys.argv[2:]]))
    if target == "replay-nlu":
        sys.exit(subprocess.call([sys.executable, "tools/replay_nlu.py", *sys.argv[2:]]))
    if target in {"test-fast", "test", "package"}:
        run("python", "tools/check_spec.py")
        run("python", "tools/guard.py")
        run("lint-imports")
        run("ruff", "check")
        run("mypy", "--strict")
        run("python", "-m", "pytest", "-q")
        run("npm", "run", "check")
    if target in {"test", "run", "say", "package"}:
        run("npm", "run", "build")
        run("python", "-m", "tools.product_scan")
        if target == "run":
            run("npm", "start")
        else:
            run(
                "node",
                "--test",
                "tests/desktop-exit.test.mjs",
                "tests/backend-exit.test.mjs",
                "tests/desktop-content.test.mjs",
                "tests/desktop-captures.test.mjs",
            )
            run("npm", "test", "--", task or "T01")
        if target == "package":
            run("python", "tools/package.py")
            run("python", "tools/test_install.py", *sys.argv[3:])
    elif target == "bench":
        run("python", "-m", "pytest", "-q", "-k", pack or "gis")
    elif target != "test-fast":
        raise SystemExit(
            "test-fast | test | run | say | bench | replay-nlu | replay-flows | replay-points | replay-coordinates | replay-samples | package"
        )
