"""Report file columns in east/north/height order, including swapped legacy tables."""

import base64
import json
import sqlite3

import pytest
from sa_agent.work import Service
from sa_data.result_archive import survey_package
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_csv_points import table
from test_helmert import Q as HELMERT
from test_helmert import sample as spatial
from test_lineage import run
from test_survey import Q, survey_points
from test_survey_bundle import unpack


def columns(e, n, h):
    return {
        "source": {"east": e, "north": n, "height": h},
        "reference": {"east": "ref_" + e, "north": "ref_" + n, "height": "ref_" + h},
    }


def transposed(order):
    raw = survey_points(legacy=True, reverse=order == "NE")
    lines = [line.split(",")[::-1] for line in raw.splitlines()]
    lines[0] = [field.replace("x", "X").replace("z", "Z") for field in lines[0]]
    return table("\n".join(",".join(row) for row in lines), xy_order=order)


@pytest.mark.parametrize("order", ["EN", "NE"])
def test_K18_03_K02_04_legacy_axes_through_rename_and_reopen(tmp_path, order):
    e, n = ("X", "y") if order == "EN" else ("y", "X")
    expected = columns(e, n, "Z")
    f = transposed(order)
    for command in ("data.summary", "data.check"):
        layer = execute(command, {}, [f]).result["layers"][0]
        assert layer["inputColumns"] == expected
    checked = execute("survey.fit", Q, [f])
    assert checked.result["inputColumns"] == expected
    notice = next(line for line in checked.notices if "东、北、高" in line)
    assert f"源点 {e}、{n}、Z" in notice and f"参考点 ref_{e}、ref_{n}、ref_Z" in notice
    assert "未标注投影和高程基准" in notice
    path = tmp_path / "原始列.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    result = run(app, key, "求四参数，EPSG:4547，椭球高", [f])["current"]
    assert notice in result["notices"] and result["inputColumns"] == expected
    app = Service(Project(path))
    assert run(app, key, "标题改为核对")["current"]["inputColumns"] == expected
    for version in (1, 2):
        packed = execute(
            "survey.archive", {"version": version}, [], workspace=ProjectRef(app.db.path, key)
        )
        assert not packed.error and notice in packed.notices
        params = unpack(base64.b64decode(packed.result["archive"]))[0]
        assert params["input_columns"] == expected
        assert params["epsg"] == 4547 and params["datum"] == "椭球高"


def test_K02_04_helmert_named_axes_ignore_unused_file_hint():
    f = spatial().model_copy(update={"xy_order": "NE"})
    checked = execute("survey.helmert", HELMERT, [f])
    assert checked.result["inputColumns"] == columns("E", "N", "H")
    assert any("参考点 ref_E、ref_N、ref_H" in s for s in checked.notices)
    assert "EPSG:32650" in str(checked.notices)


@pytest.mark.parametrize("mode", ["edited", "old"])
def test_K01_05_verify_column_bindings_and_preserve_previous_archives(tmp_path, mode):
    app = Service(Project(tmp_path / "复查.smartapp"))
    key = app.db.create()
    run(app, key, "求四参数，EPSG:4547，椭球高", [transposed("NE")])
    with sqlite3.connect(app.db.path) as db:
        row = json.loads(db.execute("SELECT result FROM versions").fetchone()[0])
        if mode == "edited":
            row["inputColumns"]["reference"]["east"] = "ref_X"
        else:
            row.pop("inputColumns")
            row["notices"] = [v for v in row["notices"] if "东、北、高" not in v]
        db.execute("UPDATE versions SET result=?", (json.dumps(row),))
    replay = execute("survey.archive", {}, [], workspace=ProjectRef(app.db.path, key))
    if mode == "edited":
        assert replay.error == "integrity" and not replay.result
    else:
        raw = base64.b64decode(replay.result["archive"])
        assert raw == survey_package(row) and "input_columns" not in unpack(raw)[0]
