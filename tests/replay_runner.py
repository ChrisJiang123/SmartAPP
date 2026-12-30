"""Run a generated archive comparison in its own temporary collection root."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path


def run_generated(source: str) -> int:
    tests = Path(__file__).resolve().parent
    root = tests.parent
    env = {key: value for key, value in os.environ.items() if not key.startswith("PYTEST_")}
    env.pop("PYTHONOPTIMIZE", None)
    search = [str(tests), str(root / "core"), str(root)]
    search.extend(
        str(Path(folder).resolve()) for folder in env.get("PYTHONPATH", "").split(os.pathsep) if folder
    )
    with tempfile.TemporaryDirectory(prefix="smartapp-replay-") as folder:
        # Pytest may otherwise enumerate unrelated, short-lived siblings under the shared temp folder.
        work = Path(folder).resolve()
        (work / "pytest.ini").write_text("[pytest]\n", encoding="utf8")
        script = work / "test_comparison.py"
        script.write_text(source, encoding="utf8")
        env.update(
            PYTHONPATH=os.pathsep.join(dict.fromkeys(search)),
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONUTF8="1",
            TMPDIR=str(work),
            TEMP=str(work),
            TMP=str(work),
        )
        return subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "pytest",
                "-c",
                "pytest.ini",
                "--rootdir=.",
                "-q",
                "--noconftest",
                "-p",
                "no:cacheprovider",
                "--tb=short",
                script.name,
            ],
            cwd=work,
            env=env,
            check=False,
        ).returncode
