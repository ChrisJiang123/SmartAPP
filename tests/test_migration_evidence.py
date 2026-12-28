"""A checked cross-reference from every selected inventory entry to its live regression."""

from collections import Counter
from pathlib import Path

from sa_tools.registry import COMMANDS


def table(path):
    rows = Path(path).read_text("utf-8").splitlines()
    return [
        [cell.strip() for cell in line.strip("|").split("|")] for line in rows if line.startswith("|")
    ][2:]


def test_K18_01_K18_03_migration_evidence_covers_selection():
    inventory = table("docs/migration/inventory.md")
    selected = {row[0] for row in inventory if row[3] in {"搬", "改后搬"}}
    evidence = table("docs/migration/coverage.md")
    assert selected and Counter(row[0] for row in evidence) == Counter(selected)
    for _, module, command, test, scope in evidence:
        assert Path(module).is_file() and module.startswith(("core/", "tests/"))
        assert command in COMMANDS and scope
        assert test.startswith("tests/test_") and Path(test).is_file()
        assert "def test_" in Path(test).read_text("utf-8")
