"""Apply the archived survey reader's own domain before any plane or spatial fit."""

import math

import pytest
from sa_data.survey import read_pairs
from sa_tools.registry import execute
from test_csv_points import table
from test_survey import Q, survey_points


def changed(column, replacement):
    rows = [row.split(",") for row in survey_points().splitlines()]
    rows[6][column] = replacement
    return table("\r\n".join(",".join(reversed(row)) for row in rows))


@pytest.mark.parametrize("column", range(2, 8))
@pytest.mark.parametrize("number", ["100000000", "-100000000", "1.01e8", "-1e125"])
def test_K18_03_K01_03_out_of_range_locates_original_column_before_fit(column, number):
    file = changed(column, number)
    report = execute("data.summary", {}, [file])
    layer = report.result["layers"][0]
    assert layer["issues"] == ["survey_rows"] and layer["rowReport"]["total"] == 1
    for cmd, q in [("data.check", {}), ("survey.fit", Q)]:
        reply = execute(cmd, q, [file])
        assert reply.error == "survey_rows" and not reply.result and len(reply.notices) == 1
        msg = reply.notices[0]
        assert "第 7 行" in msg and f"第 {8 - column} 列" in msg and "绝对值" in msg
        assert msg in layer["summary"]


@pytest.mark.parametrize("column", range(2, 8))
@pytest.mark.parametrize("sign", [-1, 1])
def test_K18_03_next_float_inside_is_parsed_before_geographic_checks(column, sign):
    value = math.nextafter(sign * 1e8, 0)
    rows, _ = read_pairs(changed(column, repr(value)))
    assert (
        getattr(rows[5], ["east", "north", "height", "ref_east", "ref_north", "ref_height"][column - 2])
        == value
    )


@pytest.mark.parametrize("size", [80, 81])
def test_K18_03_K01_03_identifier_reader_is_consistent_across_files(size):
    name = "点" * size
    file = changed(0, name)
    report = execute("survey.fit", Q, [file])
    if size == 80:
        assert not report.error and name in str(report.result)
    else:
        assert report.error == "survey_rows" and not report.result
        assert "第 7 行" in report.notices[0] and "第 8 列" in report.notices[0]
        assert "80" in report.notices[0] and name not in report.notices[0]
