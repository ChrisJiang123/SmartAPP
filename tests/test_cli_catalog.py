"""Reproduce each conversational operation from actual CLI arguments and source bytes."""

import base64
import json
import shutil
import sys

import pytest
from sa_agent import work
from sa_tools import cli
from sa_tools.project import Project
from sa_tools.registry import execute
from test_command_phrases import HISTORY, UTTERANCES
from test_lineage import run


@pytest.mark.parametrize("name", [*UTTERANCES, *HISTORY])
@pytest.mark.parametrize("index", range(3))
def test_K03_06_K18_02_dialogue_matches_dry_run_and_repeated_batch(
    tmp_path, monkeypatch, capsysbinary, name, index
):
    path = tmp_path / "会话.smartapp"
    app = work.Service(Project(path))
    k = app.db.create()
    if name in HISTORY:
        required, phrases = HISTORY[name]
        source, setup = UTTERANCES[required]
        assert run(app, k, setup[0], source())["current"]
        # Compare to the same history snapshot, before the chat reply is recorded.
        target = tmp_path / "命令行 副本.smartapp"
        shutil.copytree(path, target)
        inputs = []
        flags = ["--project", str(target), "--chat", k]
    else:
        source, phrases = UTTERANCES[name]
        inputs = source()
        flags = ["--input"]
        for doc in inputs:
            file = tmp_path / doc.name
            content = (
                doc.content.encode("utf-8")
                if file.suffix.lower() in (".geojson", ".json")
                else base64.b64decode(doc.content, validate=True)
            )
            file.write_bytes(content)
            flags.append(str(file))
    observed = []

    def capture(route, params, *args, **kwargs):
        reply = execute(route, params, *args, **kwargs)
        observed.append((route, params, reply.model_dump(mode="json")))
        return reply

    monkeypatch.setattr(work, "execute", capture)
    run(app, k, phrases[index], inputs)
    [(command, params, expected)] = observed
    assert name == command and not expected["error"]

    def read_inputs():
        if inputs:
            return [(tmp_path / doc.name).read_bytes() for doc in inputs]
        return {p.relative_to(target): p.read_bytes() for p in target.rglob("*") if p.is_file()}

    raw = read_inputs()

    def invoke(*extra):
        monkeypatch.setattr(
            sys,
            "argv",
            ["smartapp", "run", name, *flags, "--params", json.dumps([params, params]), *extra],
        )
        code = cli.main()
        output = json.loads(capsysbinary.readouterr().out)
        assert code == 0 and output["command"] == command
        return output

    preview = invoke("--dry-run")
    assert preview["dryRun"] and preview["inputs"] == len(inputs) and len(preview["params"]) == 2
    assert read_inputs() == raw
    result = invoke()
    assert read_inputs() == raw
    assert result["results"] == [expected, expected]
