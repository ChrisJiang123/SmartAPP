"""Compare survey CSV inputs, six coordinates, roles and rejected records with archive B."""

import argparse
import base64
import hashlib
from collections.abc import Callable
from pathlib import Path

from replay_change import run as run_tests
from replay_point_table import HASHES as POINT_HASHES
from replay_point_table import csv_backend
from replay_professional import DIGESTS
from sa_data.survey import read_pairs
from sa_spec.models import File, Json
from sa_tools.registry import execute
from test_survey import Q

TABLE = "smartgis/survey_points.py"
HASHES = {name: POINT_HASHES[name] for name in ("smartgis/csv_reading.py", "core/sg_data/formats.py")}
HASHES[TABLE] = DIGESTS[TABLE]


def source(raw: bytes) -> File:
    return File(
        name="测量点对.csv", content=base64.b64encode(raw).decode(), codec="utf-8", xy_order="EN"
    )


def compare(raw: bytes, header: list[str], expected: list[list[object]]) -> None:
    file = source(raw)
    ask = execute("data.check", {}, [file.model_copy(update={"xy_order": None})])
    assert ask.error == "csv_axes" and ask.choice and ask.choice["kind"] == "xy_order"
    checked = execute("data.check", {}, [file])
    assert not checked.error and not checked.result["issues"]
    (layer,) = checked.result["layers"]
    assert layer["fields"] == header and layer["count"] == len(expected)
    assert layer["controls"] == sum(row[1] == "control" for row in expected)
    assert layer["checks"] == sum(row[1] == "check" for row in expected)
    text = raw.decode("utf-8-sig").encode()
    assert layer["pairReading"]["utf8Sha256"] == hashlib.sha256(text).hexdigest()
    assert layer["pairReading"]["utf8Bytes"] == len(text)
    rows, _ = read_pairs(file)
    assert [
        [r.name, r.role, r.east, r.north, r.height, r.ref_east, r.ref_north, r.ref_height]
        for r in sorted(rows, key=lambda row: row.role != "control")
    ] == expected
    fit = execute("survey.fit", Q, [file])
    assert not fit.error and fit.result["pairReading"] == layer["pairReading"]
    assert fit.result["inputColumns"] == layer["inputColumns"]
    assert [[r["id"], r["role"], r["east"], r["north"]] for r in fit.result["rows"]] == [
        row[:4] for row in expected
    ]


def reject(raw: bytes, report: Json) -> None:
    file = source(raw)
    for command, params in (("data.check", {}), ("survey.fit", Q)):
        rejected = execute(command, params, [file])
        assert rejected.error == "survey_rows" and not rejected.result
    details = execute("data.summary", {}, [file]).result["layers"][0]["rowReport"]
    assert details["total"] == report["total"] and "私有" not in str(details)
    for example, previous in zip(details["examples"], report["rows"], strict=True):
        assert example.startswith(f"第 {previous['line']} 行，")
        if cols := previous["columns"]:
            physical = "、".join(map(str, cols))
            assert f"第 {physical} 列" in example


def prepare(read: Callable[[str], bytes]) -> str:
    return csv_backend(read, HASHES, TABLE, CASES)


CASES = r"""
from replay_survey_table import compare,reject
from test_survey import survey_points
ORDERS=[tuple((i*step+start)%8 for i in range(8)) for step in (1,3,5,7) for start in range(8)]
SEPARATORS=["\r","\n","\r\n"]


def encode(order,sep,rows):
    out=io.StringIO(newline="")
    writer=csv.writer(out,lineterminator=sep,quoting=csv.QUOTE_ALL)
    for row in [FIELDS,*rows]:
        writer.writerow([row[i] for i in order if i<len(row)])
    return out.getvalue().encode("utf-8-sig" if order[0]%2 else "utf-8")


def fixture():
    rows=[line.split(",") for line in survey_points(legacy=True).splitlines()[1:]]
    rows[0][0]='001,"甲"'
    rows[1][0]='  0001  '
    rows[1][4]='+4.10e1'
    return rows


@pytest.mark.parametrize("order",ORDERS)
@pytest.mark.parametrize("sep",SEPARATORS)
@pytest.mark.parametrize("reverse",[False,True])
def test_pair_table(order,sep,reverse):
    rows=fixture()
    raw=encode(order,sep,rows[::-1] if reverse else rows)
    header,groups=read_points(raw)
    compare(raw,header,[[key,role,*values] for role,points in group_items(groups) for key,values in points])


@pytest.mark.parametrize("order",ORDERS)
@pytest.mark.parametrize("sep",SEPARATORS)
def test_record_diagnostics(order,sep):
    rows=fixture()
    # Preserve the record's starting line, including after an embedded physical newline.
    rows.append(["私有\n点号",*rows[0][1:]])
    rows.append(["私有","unknown",*rows[1][2:]])
    rows.append(rows[1])
    rows.append(["私有","check",*rows[0][2:5],*rows[2][5:]])
    rows.append(["私有","check","500411","3320123",*rows[2][4:]])
    rows.append(rows[2][:-1])
    for i,value in enumerate(["100000000","-100000000","Inf","NaN","一","1e309"]):
        row=rows[3][:]
        row[2+i]=value
        rows.append(row)
    raw=encode(order,sep,rows)
    with pytest.raises(RowProblem) as error:
        read_points(raw)
    assert error.value.report["total"]==12
    reject(raw,error.value.report)


@pytest.mark.parametrize("order",ORDERS)
def test_exact_role_before_point_name(order):
    rows=fixture()
    for name,role in (("","unknown"),("",""),("甲"," control"),("乙","check "),("丙","\tcheck"),("丁","control　")):
        rows.append([name,role,*rows[0][2:]])
    raw=encode(order,"\r\n",rows)
    with pytest.raises(RowProblem) as error:
        read_points(raw)
    assert error.value.report["total"]==6
    assert all(problem["field"]=="role" for problem in error.value.report["rows"])
    reject(raw,error.value.report)
"""


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run_tests(cli.parse_args().archive, prepare))
