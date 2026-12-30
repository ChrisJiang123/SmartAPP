"""The result ledger describes only the checks which actually ran."""

from collections import Counter

import pytest

from tools.check_inventory_calls import routes
from tools.replay_migration import ROOT, evidence, jobs


def receipt():
    return {job: 0 for job in jobs(ROOT)}


def document():
    return (ROOT / "docs/migration/evidence.md").read_text("utf8")


def test_K18_02_K18_03_each_route_has_a_check_and_comparison_scope():
    checks = receipt()
    rows = evidence(document(), checks)
    claims = routes()
    assert len(rows) == len(claims) == 47
    assert {r["original"]: r["command"] for r in rows} == {c.original: c.command for c in claims}
    assert all(r["checksPassed"] and r["scope"] and set(r["checks"]) <= set(checks) for r in rows)
    assert set(Counter(r["method"] for r in rows)) == {"原测试", "原算法", "原样例", "清单"}
    assert all(set(r["checks"]) - {"inventory", "dialogues"} for r in rows)
    assert {q for row in rows for q in row["questions"]} == {5, 6, 7, 8}
    assert [row["original"] for row in rows if 8 in row["questions"]] == ["smartgis/projected_crs.py"]
    assert not any("equivalent" in row for row in rows)
    assert all(
        ("dialogues" in row["checks"])
        == (row["original"] not in {"tests/", "bench/", "examples/", "smartgis/plan_templates.py"})
        for row in rows
    )
    assert all("inventory" in row["checks"] for row in rows)


@pytest.mark.parametrize("status", [None, 1, 3])
def test_K18_03_one_failed_comparison_affects_only_dependent_rows(status):
    plan = receipt()
    bad = "tests/replay_vector_geometry.py"
    plan[bad] = status
    rows = evidence(document(), plan)
    affected = [r for r in rows if not r["checksPassed"]]
    assert any(r["original"] == "smartgis/parcel_geometry.py" and 7 in r["questions"] for r in affected)
    assert 0 < len(affected) < len(rows)
    assert all((bad in r["checks"]) != r["checksPassed"] for r in rows)


def test_K18_03_reject_missing_duplicate_unknown_and_incomplete_claims():
    text = document()
    line = next(row for row in text.splitlines() if row.startswith("| smartgis/parcel_geometry.py "))
    for replacement in [
        "",
        line + "\n" + line,
        line.replace("parcel_geometry.py", "missing.py"),
        line.replace("原算法", "统一通过"),
        line.replace("tests/replay_vector_geometry.py", "tests/replay_unused.py"),
        line.replace("| 7 |", "| 0 |"),
        line.rsplit("|", 2)[0] + "|   |",
    ]:
        assert replacement != line
        with pytest.raises(ValueError):
            evidence(text.replace(line, replacement), receipt())
