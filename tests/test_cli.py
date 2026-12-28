import json
import subprocess
import sys
from pathlib import Path

from test_gis import Q, files


def invoke(*args):
    proc = subprocess.run(
        [sys.executable, "-m", "sa_tools.cli", "run", *args],
        encoding="utf8",
        capture_output=True,
        check=False,
    )
    return proc.returncode, json.loads(proc.stdout)


def test_K03_06_dry_run_and_bad_batch(tmp_path):
    missing = tmp_path / "不读取.geojson"
    status, result = invoke(
        "gis.buffer", "--params", json.dumps(Q), "--dry-run", "--input", str(missing), str(missing)
    )
    assert not status and result["dryRun"] and not missing.exists()
    status, result = invoke("gis.near", "--sample", "--params", json.dumps([Q, Q | {"radius": -1}]))
    assert status and result["error"] == "params" and "results" not in result


def test_K03_06_replay_unicode(tmp_path):
    inputs = []
    for f in files():
        path = tmp_path / f.name
        path.write_text(f.content, encoding="utf8")
        inputs.append(str(path))
    before = [Path(p).read_bytes() for p in inputs]
    status, result = invoke(
        "gis.near", "--input", *inputs, "--params", json.dumps([Q, Q | {"radius": 800}])
    )
    assert not status
    assert [r["result"]["count"] for r in result["results"]] == [1, 2]
    status, result = invoke("data.check", "--input", *inputs, "--params", "{}")
    assert not status and result["results"][0]["result"]["issues"] == []
    assert before == [Path(p).read_bytes() for p in inputs]


def test_K03_02_bad_command():
    status, result = invoke("unknown", "--params", "{}", "--sample")
    assert status and result["error"] == "command"
