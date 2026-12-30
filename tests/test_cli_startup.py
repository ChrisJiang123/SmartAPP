"""Check startup work in a new interpreter, independent of the machine's speed."""

import subprocess
import sys

import pytest

PROBE = """
import sys
from sa_tools.cli import main

try:
    status = main()
except SystemExit as exc:
    status = exc.code
print(*sorted(name for name in sys.modules if "." not in name or name.startswith("sa_")),
      file=sys.stderr)
sys.exit(status)
"""


def probe(*args, status=0):
    proc = subprocess.run(
        [sys.executable, "-c", PROBE, *args], capture_output=True, check=False, encoding="utf8"
    )
    assert proc.returncode == status, proc.stderr
    return proc.stdout, set(proc.stderr.split())


@pytest.mark.parametrize("args", [(), ("run",), ("describe",)])
def test_K03_06_help_before_loading_any_commands(args):
    help_text, loaded = probe(*args, "--help")
    assert "smartapp" in help_text
    assert not loaded.intersection(
        {"sa_tools.registry", "sa_spec.models", "sa_tools.project", "numpy", "shapely", "pyproj"}
    )
