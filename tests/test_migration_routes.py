"""Connect the per-module inventory to verified request and CLI families."""

import base64
import json

import pytest
from sa_agent import work
from sa_tools.project import Project
from sa_tools.registry import COMMANDS, execute
from test_archive import sample_zip
from test_cli import invoke
from test_command_phrases import HISTORY, SYSTEM, UTTERANCES
from test_gis import files
from test_lineage import run
from test_migration_evidence import table
from test_summary_dialogue import PACK, PLAIN


def test_K18_01_K18_02_K18_03_each_inventory_command_has_three_spoken_routes():
    phrases = {name: words for name, (_, words) in {**HISTORY, **UTTERANCES}.items()}
    phrases.update({"data.summary": PLAIN, "data.unpack": PACK})
    assert SYSTEM == {"project.clear", "project.expire", "project.records"}
    assert set(phrases) == set(COMMANDS) - SYSTEM
    for _, _, command, _, _ in table("docs/migration/coverage.md"):
        assert command in phrases and len({s.strip() for s in phrases[command] if s.strip()}) >= 3


@pytest.mark.parametrize("words", PACK + PLAIN)
def test_K03_06_K18_02_summary_input_matches_cli_batch(tmp_path, monkeypatch, words):
    app = work.Service(Project(tmp_path / "摘要.smartapp"))
    k = app.db.create()
    archive = words in PACK
    inputs = [sample_zip()] if archive else files()
    observed = []

    def trace(name, params, *args, **kwargs):
        report = execute(name, params, *args, **kwargs)
        observed.append((name, params, report.model_dump(mode="json")))
        return report

    monkeypatch.setattr(work, "execute", trace)
    state = run(app, k, words, inputs)
    assert state["pending"] and not state["current"]
    assert [n for n, *_ in observed] == (
        ["data.unpack", "data.summary"] if archive else ["data.summary"]
    )
    name, params, expected = observed[0]
    assert not expected["error"]
    paths = [tmp_path / f.name for f in inputs]
    args = (name, "--params", json.dumps([params, params]), "--input", *map(str, paths))
    status, plan = invoke(*args, "--dry-run")
    assert status == 0 and plan["inputs"] == (None if archive else len(paths))
    assert not any(f.exists() for f in paths)
    for file, path in zip(inputs, paths, strict=True):
        path.write_bytes(base64.b64decode(file.content) if archive else file.content.encode())
    raw = [p.read_bytes() for p in paths]
    status, results = invoke(*args)
    assert status == 0 and results["results"] == [expected, expected]
    assert [p.read_bytes() for p in paths] == raw
