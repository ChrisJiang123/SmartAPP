"""Archive B CSV reports count logical survey records, using original line and field positions."""

import csv
import io
import json

import pytest
from sa_tools.registry import execute
from test_csv_points import table
from test_survey import Q as PLANE
from test_survey import survey_points


def reversed_pairs(sep="\r\n"):
    rows = list(csv.reader(io.StringIO(survey_points(legacy=True))))
    rows.append(["008", "check", "500012", "3320045", "bad", "500013", "3320044", "21"])
    rows[2][0] = "私有点号\n内部数据"
    rows[3][1] = "坏值"
    rows[4][7] = "NaN"
    rows[5][0] = rows[1][0]
    rows[6][2:4] = rows[1][2:4]
    rows[7][5:7] = rows[1][5:7]
    rows[8].pop()
    stream = io.StringIO(newline="")
    csv.writer(stream, lineterminator=sep).writerows(row[::-1] for row in rows)
    return table(stream.getvalue(), xy_order="EN")


@pytest.mark.parametrize("sep", ["\n", "\r\n"])
def test_K18_03_K01_03_one_issue_per_record_without_disclosing_cells(sep):
    source = reversed_pairs(sep)
    expected = [
        (3, "id", "8"),
        (5, "role", "7"),
        (6, "ref_z", "1"),
        (7, "id", "8"),
        (8, "x、y", "6、5"),
        (9, "ref_x、ref_y", "3、2"),
        (10, "7 列", None),
        (11, "z", "4"),
    ]
    for command, options in [("data.check", {}), ("survey.fit", PLANE)]:
        reply = execute(command, options, [source])
        assert reply.error == "survey_rows" and not reply.result
        assert len(reply.notices) == len(expected)
        for (line, reason, columns), notice in zip(expected, reply.notices, strict=True):
            assert notice.startswith(f"第 {line} 行") and reason in notice
            if columns:
                assert f"第 {columns} 列" in notice
            if line in {7, 8, 9}:
                assert "第 2 行" in notice
        assert not any(
            term in str(reply) for term in ["私有点号", "内部数据", "坏值", "500012", "3320044"]
        )


@pytest.mark.parametrize(
    ("count", "head", "row", "col"),
    [
        (2000, "id,x,y", "Bad,not-x,not-y", 2),
        (10000, "id,role,x,y,z,ref_x,ref_y,ref_z", "Bad,check,not-x,not-y,0,0,0,0", 3),
    ],
)
def test_K01_03_K18_03_error_counts_and_report_bounds(count, head, row, col):
    bad = table(head + "\n" + (row + "\n") * count, xy_order="EN")
    reply = execute("data.check", {}, [bad])
    report = reply.notices
    assert reply.error and not reply.result
    assert len(report) == 9 and f"{count} 条" in report[0]
    for index, item in enumerate(report[1:], 2):
        assert item.startswith(f"第 {index} 行") and f"第 {col} 列" in item
    assert len(json.dumps(report, ensure_ascii=False).encode()) < 4096
