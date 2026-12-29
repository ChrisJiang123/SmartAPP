"""Archive B site_columns.read_points uses an inclusive boundary for ordinary points."""

import math

import pytest
from sa_data.csv_points import CsvChoice, convert
from sa_tools.registry import execute
from test_csv_points import table
from test_declared_buffer import school
from test_gis import Q
from test_site_columns import SELECTION


def site(column, text, picked, code):
    header = ["附记", "纵距", "测站编码", "横距"] if picked else ["附记", "N", "id", "E"]
    row = ["私有", "3300001", "B", "500001"]
    row[column] = text
    return table(
        "\r".join([",".join(header), "私有,3300000,A,500000", ",".join(row)]),
        source_epsg=code,
        **(SELECTION if picked else {}),
    )


@pytest.mark.parametrize("picked", [True, False])
@pytest.mark.parametrize("column", [1, 3])
@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("code", [None, 4547])
def test_K18_03_K01_03_first_float_outside_names_row_and_column_before_source(
    picked, column, sign, code
):
    text = repr(math.nextafter(sign * 1e8, sign * math.inf))
    file = site(column, text, picked, code)
    info = execute("data.summary", {}, [file]).result["layers"][0]
    assert info["issues"] == ["csv_rows"] and info["rowReport"]["total"] == 1
    (message,) = info["rowReport"]["examples"]
    assert "第 3 行" in message and f"第 {column + 1} 列" in message
    assert "绝对值" in message and "100000000" in message
    assert "私有" not in message and text not in message
    for cmd, query, rest in [("data.check", {}, []), ("gis.buffer", Q, [school()[1]])]:
        report = execute(cmd, query, [file, *rest])
        assert report.error == "csv_rows" and report.notices == [message]
        assert not report.result and not report.choice


@pytest.mark.parametrize("column", [1, 3])
@pytest.mark.parametrize("text", ["-1e8", "+1.0e8", "99999999.99999999", "-99999999.99999999"])
def test_K18_03_reader_includes_edge_but_requires_projection(column, text):
    file = site(column, text, True, None)
    with pytest.raises(CsvChoice) as caught:
        convert(file, allow_site=True)
    assert caught.value.choice["kind"] == "source_epsg"
    assert execute("data.check", {}, [file]).error == "csv_source"


def test_K18_03_K01_03_excessive_coordinates_use_the_same_bounded_report():
    doc = table("id,E,N\n" + "\n".join(f"{i},-1.1e8,1e9" for i in range(11)))
    report = execute("data.summary", {}, [doc]).result["layers"][0]["rowReport"]
    assert report["total"] == 11 and len(report["examples"]) == 8
    assert all("第 2 列" in msg and "第 3 列" not in msg for msg in report["examples"])
    assert execute("data.check", {}, [doc]).notices[1:] == report["examples"]
