"""Compare the original single-step undo language with actual reopened projects."""

import argparse
import ast
import hashlib
import itertools
import re
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path

from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue, Json
from sa_tools.project import Project
from test_declared_buffer import school
from test_lineage import run

from tools.replay_migrated import REVISION

HISTORY = "core/sg_agent/checkpoints.py"
CASES = "tests/test_revision_checkpoints.py"
DIGESTS = {
    HISTORY: "b2f2e702d14d60a793ea8de489c773bbc0ae8c94666bd2bce27ad7e7277b5b5d",
    CASES: "008e2a2958996b4fb22f85542567ba3846d598db1d495b5d6e1e1169825b89d6",
}


def source(name: str, raw: bytes) -> ast.Module:
    if hashlib.sha256(raw).hexdigest() != DIGESTS[name]:
        raise ValueError(f"归档摘要不符 {name}")
    return ast.parse(raw.decode("utf-8-sig"))


def phrases() -> Iterator[str]:
    forms = ["", "上一步"] + [
        p + q + "修改" for p in ("刚才", "上次", "上一条", "上一步") for q in ("", "的")
    ]
    body = [verb + form for verb in ("撤销", "撤回") for form in forms]
    body.extend(["回到上一版", "退回上一版", "恢复到上一版", "退回去"])
    pieces = itertools.product(
        ["", "不对", "不对,", "不对，", "不对。"],
        ["", "请"],
        ["", "帮我"],
        ["", "再"],
        body,
        ["", "。", ".", "!", "！"],
    )
    for phrase in pieces:
        yield "".join(phrase)


def compare_undo(pattern: re.Pattern[str]) -> int:
    count = 0
    for words in phrases():
        assert pattern.fullmatch(words), words
        assert parse(words, {"radius": 300}).action == "undo", words
        count += 1
    return count


def assignment(tree: ast.AST, key: str) -> ast.expr:
    (value,) = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == key
    ]
    return value


def messages(test: ast.FunctionDef, undo: str) -> list[str]:
    calls = sorted(
        [
            n
            for n in ast.walk(test)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "send"
        ],
        key=lambda n: n.lineno,
    )
    return [
        undo
        if isinstance(n.args[2], ast.Name) and n.args[2].id == "UNDO"
        else str(ast.literal_eval(n.args[2]))
        for n in calls
    ]


def replay(root: Path, cases: ast.Module) -> None:
    goal = ast.literal_eval(assignment(cases, "GOAL"))
    undo = ast.literal_eval(assignment(cases, "UNDO"))
    tests = {node.name: node for node in cases.body if isinstance(node, ast.FunctionDef)}
    alternate = tests["test_K07_15_exact_undo_of_alternating_changes"]
    (params,) = alternate.decorator_list
    assert isinstance(params, ast.Call)
    units = ast.literal_eval(params.args[1])
    assert len(units) == 2
    distance, area, back, again, previous, _ = messages(alternate, undo)
    path = root / "版本复核.smartapp"

    def send(key: str, words: str, initial: bool = False) -> Json:
        return run(Service(Project(path)), key, words, school() if initial else [])

    for unit in units:
        key = Project(path).create()
        first = send(key, goal + unit, True)["current"]
        assert first["query"]["radius"] == 300
        changed = send(key, distance)
        second = changed["current"]
        assert (
            second["query"]["radius"] == 100 and changed["entries"][-1]["bufferBundle"]["version"] == 2
        )
        third = send(key, area)["current"]
        assert third["displayUnit"] == "公顷" and third["rows"] == second["rows"]
        for words, expected in ((back, second), (previous, first), ("重做", second), (again, first)):
            restored = send(key, words)
            assert restored["current"] == expected and "bufferBundle" not in restored["entries"][-1]
        assert send(key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 3

    parallel = tests["test_K07_15_same_current_plan_keeps_independent_predecessors"]
    request = assignment(parallel, "b")
    assert isinstance(request, ast.Call) and isinstance(request.args[0], ast.Call)
    (values,) = [kw.value for kw in request.args[0].keywords if kw.arg == "values"]
    radius = ast.literal_eval(values)["radius"]
    edit, other, restore = messages(parallel, undo)
    assert edit == other
    chats = {}
    for start in (goal, goal.replace("三百", str(radius))):
        key = Project(path).create()
        first = send(key, start, True)["current"]
        chats[key] = first
        assert send(key, edit)["current"]["query"]["radius"] == 100
    assert [r["query"]["radius"] for r in chats.values()] == [300, 400]
    for key, expected in reversed(chats.items()):
        assert send(key, restore)["current"] == expected

    refused = tests["test_K07_15_rejection_keeps_record_and_branch_retires_old_ticket"]
    (loop,) = [
        n
        for n in ast.walk(refused)
        if isinstance(n, ast.For) and isinstance(n.target, ast.Name) and n.target.id == "bad"
    ]
    cases_to_reject = ast.literal_eval(loop.iter)
    assert len(cases_to_reject) == 12
    differences = []
    for words in cases_to_reject:
        try:
            actual = parse(words, {"radius": 300, "area_unit": "亩"})
        except Issue:
            continue
        assert actual.action == "buffer" and actual.query == {"radius": 300, "area_unit": "亩"}
        differences.append(words)
    assert differences == ["按亩显示"]
    print("拒绝样例", len(cases_to_reject), "同一单位重复要求的差异", differences)


def verify(archive: Path) -> None:
    def read(name: str) -> ast.Module:
        return source(
            name,
            subprocess.check_output(
                [
                    "git",
                    "--no-replace-objects",
                    "-C",
                    str(archive),
                    "cat-file",
                    "blob",
                    f"{REVISION}:{name}",
                ]
            ),
        )

    compiled = assignment(read(HISTORY), "_UNDO")
    assert isinstance(compiled, ast.Call) and ast.unparse(compiled.func) == "re.compile"
    count = compare_undo(re.compile(ast.literal_eval(compiled.args[0])))
    with tempfile.TemporaryDirectory(prefix="smartapp-history-") as folder:
        replay(Path(folder), read(CASES))
    print("撤销说法", count, "交替修改 2 组，独立前序版本 2 组")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    verify(cli.parse_args().archive)
