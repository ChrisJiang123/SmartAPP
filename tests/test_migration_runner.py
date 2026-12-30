"""All historical comparisons must run even if one suite fails."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tools import replay_migration as runner
from tools.replay_migrated import REVISION


def test_K18_03_K18_04_cover_declared_archive_entry_points(tmp_path):
    files = [*runner.ROOT.glob("tools/*.py"), *runner.ROOT.glob("tests/replay_*.py")]
    expected = {
        p.relative_to(runner.ROOT).as_posix()
        for p in files
        if p.name != "replay_migration.py" and '"--archive"' in p.read_text("utf8")
    }
    plan = runner.jobs(tmp_path)
    assert {args[0] for args in plan.values() if "--archive" in args} == expected
    assert len(plan) == len(expected) + 2
    assert plan["inventory"] == ["tools/check_inventory_calls.py"]
    assert plan["dialogues"][:3] == ["-m", "pytest", "-q"]
    assert "tests/test_inventory_dialogues.py" in plan["dialogues"]
    assert "tests/test_command_equivalence.py" in plan["dialogues"]


@pytest.mark.parametrize("failure", [None, "error", "launch"])
def test_K18_03_separate_processes_preserve_failures_and_keep_paths_out_of_summary(
    tmp_path, monkeypatch, capsys, failure
):
    calls = []
    archive = tmp_path / "只读 归档"
    archive.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k only")
    monkeypatch.setenv("PYTHONOPTIMIZE", "2")
    monkeypatch.setenv("PYTHONPATH", "toolkit")

    def check(argv, *, cwd, env, check, stdout):
        calls.append(argv)
        assert argv[:2] == [sys.executable, "-B"]
        assert Path(cwd) == runner.ROOT
        assert check is False and stdout is sys.stderr
        assert not env.get("PYTHONOPTIMIZE") and not env.get("PYTEST_ADDOPTS")
        assert env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] == "1"
        assert env["PYTHONPATH"].split(os.pathsep)[:2] == [str(runner.ROOT / "core"), str(runner.ROOT)]
        if "--archive" in argv:
            assert argv[-2:] == ["--archive", str(archive)]
        if len(calls) == 2 and failure == "launch":
            raise OSError(str(archive))
        return subprocess.CompletedProcess(argv, 7 if failure and len(calls) == 2 else 0)

    monkeypatch.setattr(runner.subprocess, "run", check)
    status = runner.main(["--archive", archive.name])
    raw = capsys.readouterr().out
    result = json.loads(raw)
    plan = runner.jobs(archive)
    assert len(calls) == len(result["checks"]) == len(plan)
    assert result["revision"] == REVISION
    assert [entry["name"] for entry in result["checks"]] == list(plan)
    assert result["checks"][1]["exitCode"] == {None: 0, "error": 7, "launch": None}[failure]
    assert result["checks"][-1]["exitCode"] == 0
    assert status == int(bool(failure)) and result["passed"] is (failure is None)
    assert "只读" not in raw and str(tmp_path) not in raw
    assert not list(archive.iterdir())
    assert os.environ["PYTEST_ADDOPTS"] == "-k only"


def test_K18_03_each_process_uses_its_own_temporary_directory(tmp_path, monkeypatch):
    previous = []

    def check(argv, *, cwd, env, check, stdout):
        temp = Path(env["TMPDIR"])
        assert temp.is_dir() and temp == Path(env["TMP"]) == Path(env["TEMP"])
        assert temp not in previous and not list(temp.iterdir())
        assert not any(folder.exists() for folder in previous)
        previous.append(temp)
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(runner.subprocess, "run", check)
    assert runner.main(["--archive", str(tmp_path)]) == 0
    assert len(previous) == len(runner.jobs(tmp_path))
    assert not any(folder.exists() for folder in previous)
