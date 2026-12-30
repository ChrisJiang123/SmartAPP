"""Archive comparisons must collect only the generated file, with no ambient test filters."""

import os
from pathlib import Path

import pytest


@pytest.mark.parametrize("fails", [True, False])
def test_K18_03_isolate_archive_collection_and_exit_status(tmp_path, monkeypatch, fails):
    import replay_runner

    outer = tmp_path / "公共 临时目录"
    outer.mkdir()
    (outer / "pytest.ini").write_text("[pytest]\naddopts=-k nonexistent\n")
    (outer / "conftest.py").write_text("raise AssertionError('foreign settings')\n")
    (outer / "test_unrelated.py").write_text("raise AssertionError('unrelated data')\n")
    monkeypatch.setattr("tempfile.tempdir", str(outer))
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k selected")
    monkeypatch.setenv("PYTEST_PLUGINS", "missing_archive_plugin")
    monkeypatch.setenv("PYTHONOPTIMIZE", "1")
    marker = tmp_path / "执行记录"
    code = f"""
import os
from pathlib import Path
from sa_tools.registry import execute
from test_survey import sample

def test_selected():
    assert __debug__
    assert execute("data.check",{{}},[sample()]).result
    assert "PYTEST_ADDOPTS" not in os.environ
    assert "PYTEST_PLUGINS" not in os.environ
    assert Path.cwd()==Path(__file__).resolve().parent
    assert Path(os.environ["TMP"]).resolve()==Path.cwd()

def test_second():
    Path({str(marker)!r}).write_text(str(Path.cwd()),encoding="utf8")
    assert {not fails}
"""
    before = set(outer.iterdir())
    cwd = Path.cwd()
    assert replay_runner.run_generated(code) == int(fails)
    location = Path(marker.read_text("utf8"))
    assert location.parent == outer and not location.exists()
    assert set(outer.iterdir()) == before and Path.cwd() == cwd
    assert os.environ["PYTEST_ADDOPTS"] == "-k selected"
