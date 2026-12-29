"""Verify links to live tests. Optionally inspect names in two read-only Git snapshots."""

import argparse
import ast
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

_PATTERN = re.compile(r"test_[a-z0-9_]+\.py")


@dataclass(frozen=True)
class Differences:
    shared: int
    changed: tuple[str, ...]
    added: tuple[str, ...]


@dataclass(frozen=True)
class Summary:
    linked: int
    files: int
    functions: int
    differences: Differences | None = None


def cases(text: str) -> dict[str, str]:
    """Index module tests and methods. Local test helpers are part of the enclosing case."""
    result: dict[str, str] = {}
    for item in ast.parse(text).body:
        for node in item.body if isinstance(item, ast.ClassDef) else [item]:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith(
                "test_"
            ):
                continue
            key = f"{item.name}.{node.name}" if isinstance(item, ast.ClassDef) else node.name
            if key in result:
                raise ValueError(f"重复测试名 {key}")
            node.returns = None
            args = node.args
            for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]:
                if arg is not None:
                    arg.annotation = None
            result[key] = ast.dump(node)
    return result


def functions(text: str) -> set[str]:
    return set(cases(text))


def read_matrix(text: str, tests: Path) -> dict[str, int]:
    matrix: dict[str, int] = {}
    checked: set[str] = set()
    for line in text.splitlines():
        if not line.startswith("|") or line.startswith(("| 归档 B |", "|---")):
            continue
        old, amount, live, scope = (s.strip() for s in line.strip("|").split("|"))
        if not _PATTERN.fullmatch(old) or old in matrix or not scope or int(amount) < 1:
            raise ValueError(line)
        for name in live.split("、"):
            if name in checked:
                continue
            path = tests / name
            if (
                not _PATTERN.fullmatch(name)
                or not path.is_file()
                or not functions(path.read_text("utf8"))
            ):
                raise ValueError(name)
            checked.add(name)
        matrix[old] = int(amount)
    if not matrix:
        raise ValueError("测试清单为空")
    return matrix


def compare_archive(
    matrix: dict[str, int], revs: tuple[str, str], read: Callable[[str, str], str | None]
) -> Differences:
    shared = 0
    changed: list[str] = []
    added: list[str] = []
    a, b = revs
    for name, count in matrix.items():
        current = read(b, name)
        if current is None:
            raise ValueError(name)
        actual = cases(current)
        if len(actual) != count:
            raise ValueError(f"{name} {len(actual)} != {count}")
        previous = cases(read(a, name) or "")
        missing = previous.keys() - actual.keys()
        if missing:
            raise ValueError(f"{name} {sorted(missing)}")
        shared += len(previous)
        changed.extend(f"{name}::{key}" for key, body in previous.items() if actual[key] != body)
        added.extend(f"{name}::{key}" for key in actual.keys() - previous.keys())
    return Differences(shared, tuple(sorted(changed)), tuple(sorted(added)))


def inspect_git(archive: Path, inventory: str, matrix: dict[str, int]) -> Differences:
    a, b = re.findall(r"^-\s+\S+\s+·\s+([0-9a-f]{40})$", inventory, re.MULTILINE)

    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(archive), *args]
        ).decode("utf-8-sig")

    available = {rev: set(git("ls-tree", "--name-only", rev + ":tests").splitlines()) for rev in [a, b]}

    def read(rev: str, name: str) -> str | None:
        if name not in available[rev]:
            return None
        return git("cat-file", "blob", f"{rev}:tests/{name}")

    return compare_archive(matrix, (a, b), read)


def check(root: Path, archive: Path | None = None) -> Summary:
    docs = root / "docs" / "migration"
    inventory = (docs / "inventory.md").read_text("utf8")
    matrix = read_matrix((docs / "test-matrix.md").read_text("utf8"), root / "tests")
    required: set[str] = set()
    for line in inventory.splitlines():
        row = line.split("|")
        if len(row) > 7 and row[4] in {"搬", "改后搬"}:
            required.update(v + ".py" for v in re.findall("test_[a-z0-9_]+", row[6]))
    if not required or not required.issubset(matrix):
        raise ValueError(sorted(required - matrix.keys()))
    diff = inspect_git(archive, inventory, matrix) if archive is not None else None
    return Summary(len(required), len(matrix), sum(matrix.values()), diff)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, help="只读 Git 仓库目录")
    cli.add_argument("--changes", action="store_true", help="逐项显示同名测试内容变动和新增测试")
    args = cli.parse_args()
    if args.changes and args.archive is None:
        cli.error("--changes 需要 --archive")
    result = check(Path(__file__).resolve().parents[1], args.archive)
    print(
        f"已核对 {result.linked} 条清单线索，列入 {result.files} 份测试文件、{result.functions} 个函数。"
    )
    if diff := result.differences:
        print(
            f"两个归档同名 {diff.shared} 项，其中语法树有变化 {len(diff.changed)} 项。"
            f"归档 B 新增 {len(diff.added)} 项。没有执行旧代码。"
        )
        if args.changes:
            for label, names in [("变动", diff.changed), ("新增", diff.added)]:
                for name in names:
                    print(label, name)
