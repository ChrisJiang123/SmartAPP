"""A shifted column must not silently reassign a survey point."""

import pytest
from sa_tools.registry import execute
from test_csv_points import table
from test_survey import Q, survey_points


def wrong_role(label, *, missing_name=False, legacy=False, reverse=False):
    rows = [line.split(",") for line in survey_points(legacy=legacy).splitlines()]
    if missing_name:
        rows[2][0] = ""
    rows[2][1] = label
    if reverse:
        rows = [row[::-1] for row in rows]
    return table(
        "\r\n".join(",".join(row) for row in rows), xy_order="EN" if legacy else None, codec="utf-8"
    )


@pytest.mark.parametrize("legacy", [True, False])
@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize(
    "missing,label",
    [
        (True, "私有"),
        (True, ""),
        (False, " control"),
        (False, "control "),
        (False, "\tcheck"),
        (False, "control　"),
    ],
)
def test_K18_03_K01_03_raw_role_checked_before_identifier_and_coordinates(
    legacy, reverse, missing, label
):
    f = wrong_role(label, missing_name=missing, legacy=legacy, reverse=reverse)
    original = f.model_dump()
    record = execute("data.summary", {}, [f]).result["layers"][0]
    assert record["issues"] == ["survey_rows"]
    assert record["rowReport"]["total"] == 1
    (issue,) = record["rowReport"]["examples"]
    assert "第 3 行" in issue and "role" in issue and f"第 {7 if reverse else 2} 列" in issue
    assert "私有" not in issue and "control" in issue and "check" in issue
    for command, args in [("data.check", {}), ("survey.fit", Q)]:
        response = execute(command, args, [f])
        assert response.error == "survey_rows" and not response.result
        assert response.notices == [issue]
    assert f.model_dump() == original


def test_K18_03_keep_point_number_and_coordinate_rules():
    text = survey_points().replace("000,control,500000", "  000  ,control, 500000 ")
    result = execute("survey.fit", Q, [table(text)])
    assert not result.error
    first = result.result["rows"][0]
    assert first["role"] == "control" and first["id"] == "000" and first["east"] == 500000
