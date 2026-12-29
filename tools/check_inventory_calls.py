"""Re-run the selected migration evidence and check each route at runtime (CPython 3.12)."""

import os
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import CodeType

import pytest

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Route:
    original: str
    module: str
    command: str
    test: str


def routes() -> list[Route]:
    text = (ROOT / "docs/migration/coverage.md").read_text("utf8")
    entries: list[Route] = []
    for line in text.splitlines():
        if not line.startswith("|") or line.startswith(("|---", "| 归档条目")):
            continue
        old, module, command, test, _ = [cell.strip() for cell in line.strip("|").split("|")]
        if (
            not re.fullmatch(r"tests/test_[a-z0-9_]+\.py", test)
            or not re.fullmatch(r"(core/sa_[a-z]+|tests)/[a-z0-9_]+\.py", module)
            or not (ROOT / test).is_file()
            or not (ROOT / module).is_file()
        ):
            raise ValueError(line)
        entries.append(Route(old, module, command, test))
    if not entries or len(entries) != len({r.original for r in entries}):
        raise ValueError("清单为空或条目重复")
    return entries


@cache
def relative(name: str) -> str:
    if name.startswith("<"):
        return ""
    path = Path(name).absolute()
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else ""


class Observation:
    def __init__(self, claims: list[Route]) -> None:
        self.claims = claims
        self.modules: set[str] = set()
        self.commands: set[str] = set()
        self.described: set[str] = set()
        self.verified: set[Route] = set()
        self.active = False

    def missing(self) -> list[Route]:
        return [row for row in self.claims if row not in self.verified]

    def record(self, test: str, modules: set[str], commands: set[str]) -> None:
        for row in self.claims:
            if row.test != test or row.module not in modules:
                continue
            # Command descriptions only inspect metadata. All other paths require execution.
            metadata = row.original == "smartgis/plan_templates.py"
            if row.command in (self.described if metadata else commands):
                self.verified.add(row)

    def pytest_runtest_call(self, item: pytest.Item) -> None:
        self.modules.clear()
        self.commands.clear()
        self.described.clear()
        self.active = True

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.when != "call":
            return
        self.active = False
        if report.passed:
            path = report.nodeid.split("::", 1)[0].replace(os.sep, "/")
            self.record(path, self.modules, self.commands)

    def entered(self, code: CodeType, offset: int) -> None:
        # Include worker threads, but retain neither frames, argument values nor user data.
        if not self.active or code.co_name.startswith("<"):
            return
        name = relative(code.co_filename)
        if not name.startswith(("core/", "tests/")):
            return
        self.modules.add(name)

    def returned(self, code: CodeType, offset: int, result: object) -> None:
        if not self.active or code.co_name not in ("execute", "describe"):
            return
        if relative(code.co_filename) != "core/sa_tools/registry.py":
            return
        command = sys._getframe(1).f_locals.get("command")
        if isinstance(command, str):
            self.response(code.co_name, command, result)

    def response(self, operation: str, command: str, result: object) -> None:
        if operation == "describe":
            if isinstance(result, dict) and result.get("id") == command:
                self.described.add(command)
        elif (
            operation == "execute"
            and getattr(result, "outcome", None) in ("changed", "unchanged")
            and getattr(result, "error", True) is None
            and getattr(result, "choice", True) is None
        ):
            self.commands.add(command)


@contextmanager
def tracing(probe: Observation) -> Iterator[None]:
    """Release the selected monitoring slot even if a conversation fails."""
    from sa_tools.registry import describe, execute

    handlers = (execute.__code__, describe.__code__)
    monitor = sys.monitoring
    tool = next(i for i in (3, 4) if monitor.get_tool(i) is None)
    monitor.use_tool_id(tool, "SmartApp migration evidence")
    try:
        monitor.register_callback(tool, monitor.events.PY_START, probe.entered)
        monitor.register_callback(tool, monitor.events.PY_RETURN, probe.returned)
        for code in handlers:
            monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        monitor.set_events(tool, monitor.events.PY_START)
        yield
    finally:
        monitor.set_events(tool, 0)
        for code in handlers:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)


def main() -> int:
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "core"))
    claims = routes()
    probe = Observation(claims)
    paths = sorted({row.test for row in claims})
    with tracing(probe):
        status = pytest.main(["-q", "--tb=short", *paths], plugins=[probe])
    if status:
        return int(status)
    for row in probe.missing():
        print(f"未核实 {row.original} | {row.test} | {row.command} | {row.module}")
    print(f"同一条通过的测试中核实 {len(probe.verified)}/{len(claims)} 项命令返回结果和模块。")
    return int(bool(probe.missing()))


if __name__ == "__main__":
    raise SystemExit(main())
