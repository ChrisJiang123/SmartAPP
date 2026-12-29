"""Inspect at most two records of each role while validating the complete table."""

import json

import pytest
from sa_agent.work import Service
from sa_data import survey
from sa_tools.project import Project
from sa_tools.registry import execute
from test_cli import invoke
from test_csv_points import table
from test_lineage import run
from test_survey import survey_points


def shuffled(*, legacy=False):
    header, *rows = survey_points(legacy=legacy, reverse=legacy).splitlines()
    order = [6, 4, 1, 7, 3, 5, 0, 2]
    lines = [",".join(line.split(",")[i] for i in order) for line in [header, *rows[::-1]]]
    return "\n".join(lines) + "\n"


@pytest.mark.parametrize("legacy", [True, False])
def test_K01_03_K18_03_original_columns_and_role_examples(legacy, monkeypatch, tmp_path):
    def no_fit(*args, **kw):
        pytest.fail("unexpected fit")

    monkeypatch.setattr(survey, "solve", no_fit)
    text = shuffled(legacy=legacy)
    source = table(text, xy_order="NE" if legacy else None)
    initial = source.model_dump()
    checked = execute("data.check", {}, [source])
    assert not checked.error
    layer = checked.result["layers"][0]
    assert layer["fields"] == text.splitlines()[0].split(",")
    examples = layer["examples"]
    assert [r["id"] for r in examples] == ["003", "002", "007", "006"]
    assert [r["line"] for r in examples] == [6, 7, 2, 3]
    assert [r["role"] for r in examples] == ["control", "control", "check", "check"]
    expected = survey_points().splitlines()
    for sample in examples:
        raw = expected[int(sample["id"]) + 1].split(",")
        for key, idx in (("source", 2), ("reference", 5)):
            assert sample[key] == dict(
                zip(("east", "north", "height"), map(float, raw[idx : idx + 3]), strict=True)
            )
    assert source.model_dump() == initial
    assert "examples" not in json.dumps(execute("data.summary", {}, [source]).result)
    path = tmp_path / "点表.csv"
    path.write_bytes(text.encode("utf-8-sig"))
    opts = ("--xy-order", "NE") if legacy else ()
    status, result = invoke("data.check", "--input", str(path), "--params", "{}", *opts)
    assert status == 0 and result["results"][0]["result"]["layers"][0]["examples"] == examples
    assert path.read_bytes() == text.encode("utf-8-sig")


def test_K01_03_K18_03_roles_visible_even_when_all_points_need_review(tmp_path):
    text = shuffled()
    lines = text.splitlines()
    rows = []
    for i, line in enumerate(lines[1:]):
        data = line.split(",")
        data[7] = "500000"
        data[4] = str(3300000 + i)
        rows.append(",".join(data))
    report = execute("data.check", {}, [table("\n".join([lines[0], *rows]))])
    assert report.result["issues"] and len(report.result["layers"][0]["examples"]) == 4
    app = Service(Project(tmp_path / "同名点.smartapp"))
    k = app.db.create()
    reply = run(app, k, "数据体检", [table(text)])
    assert not reply["current"] and reply["pending"]
    assert len(reply["entries"][-1]["inspection"][0]["examples"]) == 4
    assert run(app, k, "求四参数，EPSG:4547，椭球高")["current"]["stats"]["checks"] == 4
