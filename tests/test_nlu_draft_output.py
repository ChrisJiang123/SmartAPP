"""Drafts are explicitly requested developer output, never a backlog write."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_nlu_drafts import cases

from tools.check_spec import BACKLOG, load_schema, load_yaml


def cli(data, *options, source="-"):
    result = subprocess.run(
        [sys.executable, "tools/dev.py", "replay-nlu", str(source), *options],
        input=data,
        capture_output=True,
        check=False,
    )
    if result.returncode != 2:
        assert not result.stderr
    return result.returncode, result.stdout.decode("utf8"), result.stderr.decode("utf8")


def test_K14_06_K07_03_local_draft_flag_preserves_output_and_status(tmp_path):
    source = tmp_path / "外部题目.jsonl"
    data = ("\n".join(cases()) + "\n").encode("utf-8-sig")
    source.write_bytes(data)
    active = BACKLOG.read_bytes()
    human = Path("backlog/TASKS.md")
    visible = human.read_bytes()
    code, plain, _ = cli(data)
    assert code == 1 and "drafts" not in json.loads(plain)
    asked = cli(data, "--drafts")
    assert asked == cli(b"", "--drafts", source=source)
    assert asked[0] == code
    full = json.loads(asked[1])
    work = full.pop("drafts")
    assert full == json.loads(plain)
    assert len(work) == 2 and "拒绝" in work[0]["title"]
    backlog = load_yaml(BACKLOG)
    assert work[0]["id"] == f"T{max(int(item['id'][1:]) for item in backlog['tasks']) + 1:02d}"
    load_schema("task").validate({**backlog, "tasks": backlog["tasks"] + work})
    for private in (
        str(source),
        "外部题目",
        "编号保密",
        "比较两期影像",
        "保密专业",
        "算 NDVI",
        "threshold",
        "未覆盖文本",
    ):
        assert private not in asked[1]
    assert source.read_bytes() == data and list(tmp_path.iterdir()) == [source]
    assert BACKLOG.read_bytes() == active and human.read_bytes() == visible


@pytest.mark.parametrize("strict", [True, False])
def test_K14_06_uncovered_cases_do_not_turn_into_failures(strict):
    code, text, _ = cli(cases()[2].encode(), "--drafts", *(["--require-all"] if strict else []))
    result = json.loads(text)
    assert code == int(strict) and result["drafts"] == []
    assert result["counts"] == {"uncovered": 1}


def test_K14_06_invalid_input_does_not_emit_partial_drafts():
    line = cases()[0]
    code, output, error = cli((line + "\n" + line).encode(), "--drafts")
    assert code == 2 and not output and "输入无效" in error
    assert "编号保密" not in error and "比较两期影像" not in error
