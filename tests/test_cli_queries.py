"""Reading the registry and validating arguments need no project or numerical stack."""

import json

import pytest
from sa_tools.registry import COMMANDS, describe, validate
from test_cli_startup import probe
from test_gis import Q


def read(*args, status=0):
    result, loaded = probe(*args, status=status)
    assert "sa_tools.registry" in loaded
    assert not loaded.intersection(
        {"numpy", "shapely", "tifffile", "pyproj", "sa_tools.project", "sa_tools.audit"}
    )
    assert not any(name.startswith("sa_data.") for name in loaded)
    return json.loads(result)


def test_K03_06_list_and_describe_without_computation():
    assert read("list") == {"commands": list(COMMANDS)}
    for command in ["rs.change", "project.audit", "gis.buffer"]:
        assert read("describe", command) == describe(command)
    assert read("describe", "unknown", status=1) == {"error": "command"}


def test_K03_06_validate_the_whole_batch_without_computation():
    batch = [Q, Q | {"radius": 300}]
    args = ("run", "gis.buffer", "--sample", "--dry-run", "--params")
    assert read(*args, json.dumps(batch)) == {
        "dryRun": True,
        "command": "gis.buffer",
        "inputs": 2,
        "params": [validate("gis.buffer", item).model_dump() for item in batch],
    }
    assert read(*args, json.dumps([*batch, {}]), status=1) == {"error": "params"}


@pytest.mark.parametrize("command", ["project.audit", "project.lineage"])
def test_K03_06_project_dry_run_does_not_open_a_project(command, tmp_path):
    path = tmp_path / "未创建"
    reply = read("run", command, "--project", str(path), "--chat", "abc", "--params", "{}", "--dry-run")
    assert reply["dryRun"] and reply["command"] == command and reply["inputs"] == 0
    assert not path.exists()
