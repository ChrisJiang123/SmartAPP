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
class Summary:
    linked: int
    files: int
    functions: int


def functions(text: str) -> set[str]:
    return {
        node.name
        for node in ast.walk(ast.parse(text))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")
    }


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
) -> None:
    a, b = revs
    for name, count in matrix.items():
        current = read(b, name)
        if current is None:
            raise ValueError(name)
        actual = functions(current)
        if len(actual) != count:
            raise ValueError(f"{name} {len(actual)} != {count}")
        missing = functions(read(a, name) or "") - actual
        if missing:
            raise ValueError(f"{name} {sorted(missing)}")


def inspect_git(archive: Path, inventory: str, matrix: dict[str, int]) -> None:
    a, b = re.findall(r"^-\s+\S+\s+·\s+([0-9a-f]{40})$", inventory, re.MULTILINE)

    def git(*args: str) -> str:
        return subprocess.check_output(["git", "-C", str(archive), *args]).decode("utf-8-sig")

    available = {rev: set(git("ls-tree", "--name-only", rev + ":tests").splitlines()) for rev in [a, b]}

    def read(rev: str, name: str) -> str | None:
        if name not in available[rev]:
            return None
        return git("cat-file", "blob", f"{rev}:tests/{name}")

    compare_archive(matrix, (a, b), read)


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
    if archive is not None:
        inspect_git(archive, inventory, matrix)
    return Summary(len(required), len(matrix), sum(matrix.values()))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, help="只读 Git 仓库目录")
    args = cli.parse_args()
    result = check(Path(__file__).resolve().parents[1], args.archive)
    print(
        f"已核对 {result.linked} 条清单线索，列入 {result.files} 份测试文件、{result.functions} 个函数。"
    )
    if args.archive:
        print("已检查归档函数名。没有执行旧代码。")
