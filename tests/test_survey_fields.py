"""Survey reader regressions from the archived column permutation cases."""

import pytest
from sa_tools.registry import execute
from test_csv_points import table
from test_survey import Q, survey_points


def shuffled(change, axis="EN"):
    rows = [line.split(",") for line in survey_points(legacy=True, reverse=axis == "NE").splitlines()]
    order = [6, 4, 1, 7, 3, 5, 0, 2]
    rows = [[row[j] for j in order] for row in rows]
    rows[6] = change(rows[6])
    return table("\r\n".join(",".join(row) for row in rows), xy_order=axis)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda row: row[:-1], "7 列"),
        (lambda row: row + [""], "9 列"),
        (lambda row: row[:2] + ["unknown"] + row[3:], "role"),
        (lambda row: ["nan"] + row[1:], "ref_y"),
        (lambda row: row[:6] + [" "] + row[7:], "id"),
        (lambda row: row[:3] + [""] + row[4:], "ref_z"),
        (lambda row: row[1:] + row[:1], "role"),
        (lambda row: row[:4] + ["1e400"] + row[5:], "y"),
        (lambda row: ['"'] + row[1:], "引号"),
    ],
)
@pytest.mark.parametrize("axis", ["EN", "NE"])
def test_K01_03_K18_03_reordered_invalid_row(change, reason, axis):
    file = shuffled(change, axis)
    before = file.model_copy(deep=True)
    for command, query in [("data.check", {}), ("survey.fit", Q)]:
        r = execute(command, query, [file])
        assert r.error == "survey_rows" and not r.result and len(r.notices) == 1
        assert r.notices[0].startswith("第 7 行") and reason in r.notices[0]
        assert "unknown" not in r.notices[0] and file == before


@pytest.mark.parametrize(
    ("columns", "expected"), [([0], "ID"), ([2, 3], "E、N"), ([5, 6], "REF_E、REF_N")]
)
def test_K01_03_K18_03_duplicates_locate_both_lines(columns, expected):
    rows = [line.split(",") for line in survey_points().splitlines()]
    rows[0] = [v.upper() for v in rows[0]]
    for j in columns:
        rows[6][j] = rows[3][j]
    r = execute("data.check", {}, [table("\n".join(",".join(row) for row in rows))])
    assert r.error == "survey_rows" and len(r.notices) == 1
    assert all(token in r.notices[0] for token in ("第 7 行", expected, "第 4 行", "重复"))


def test_K01_03_K18_03_ne_column_and_header_case():
    file = shuffled(lambda row: row[:5] + ["not-a-number"] + row[6:], "NE")
    r = execute("survey.fit", Q, [file])
    assert "ref_x" in r.notices[0] and "ref_y" not in r.notices[0]
    assert "not-a-number" not in r.notices[0]
    lines = survey_points().splitlines()
    lines[0] = lines[0].replace("ref_n", "Ref_N")
    rows = [lines[0]] + [",".join(line.split(",")[:6] + ["", "1"]) for line in lines[1:]] + ["bad"]
    r = execute("data.check", {}, [table("\n".join(rows))])
    assert r.error == "survey_rows" and len(r.notices) == 9
    assert "9 条" in r.notices[0] and all("Ref_N" in s for s in r.notices[1:])
