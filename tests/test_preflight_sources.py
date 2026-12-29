"""Project a copy of each selected parcel and point input for a read-only check."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_cli import invoke
from test_csv_points import table
from test_gpkg_parcels import multiple
from test_lineage import run
from test_mercator_inputs import ROW, batch, parcel_file
from test_survey import sample

QUERY = {"source": 3395, "epsg": 3857}


@pytest.mark.parametrize("kind", ["csv", "declared", "shape", "unlabelled"])
def test_K18_03_K01_03_selected_layer_and_coordinate_table(kind):
    inputs = batch(3395, kind) if kind != "unlabelled" else [table(ROW), parcel_file(3395)]
    saved = [f.model_dump() for f in inputs]
    checked = execute("data.check", QUERY, inputs)
    assert not checked.error and not checked.choice and checked.outcome == "unchanged"
    assert not checked.result["issues"]
    layers = checked.result["layers"]
    assert len(layers) == 2
    for info in layers:
        assert info["count"] == 1 and not info["assumed"]
        assert info["crs"] == 3395 and info["calculationCrs"] == 3857
        assert info["bounds"] != info["calculationBounds"]
    layer = next(info for info in layers if info["name"].endswith(".gpkg"))
    assert "attributes" not in layer and "parcel_id" in "".join(checked.notices)
    assert [f.model_dump() for f in inputs] == saved
    single = execute("data.parcel_check", QUERY, inputs[-1:])
    assert single.result["layers"][0]["calculationBounds"] == layer["calculationBounds"]
    original = execute("data.check", {}, inputs[-1:]).result["layers"][0]
    assert "summary" in original and "calculationCrs" not in original


def test_K02_02_K01_03_csv_and_layer_codes_are_not_overridden():
    conflicting = execute("data.check", QUERY, batch(3832, "csv"))
    assert conflicting.error == "csv_rows" and "第 2 行" in conflicting.notices[0]
    assert "EPSG:3395" in conflicting.notices[0]
    other = execute("data.check", QUERY, [parcel_file(3832)])
    assert other.result["issues"] == ["source_conflict"]
    assert execute("data.check", QUERY, [sample()]).error == "check_vector_only"


def test_K18_03_K01_04_reopen_preflight_before_both_picks(tmp_path):
    path = tmp_path / "地块目录.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, "检查数据，源 EPSG:4547，计算投影 EPSG:4526", [multiple()])
    for kind, name in (("gpkg_layer", "田块"), ("gpkg_id", "宗地号")):
        last = state["entries"][-1]
        assert last["choiceKind"] == kind
        assert state["pending"] and not state["current"]
        option = last["options"][last["choiceValues"].index(name)]
        state = run(Service(Project(path)), key, option)
    result = state["entries"][-1]
    info = result["inspection"][0]
    assert info["count"] == 2 and info["crs"] == 4547 and info["calculationCrs"] == 4526
    assert "EPSG:4526" in result["answer"] and "属性" not in result["answer"]
    assert "宗地号" in "".join(result["notices"])
    assert not state["current"]


def test_K03_06_K18_04_explicit_source_csv_cli(tmp_path):
    path = tmp_path / "坐标点.csv"
    path.write_text(ROW, encoding="utf-8-sig")
    before = path.read_bytes()
    code, reply = invoke("data.check", "--input", str(path), "--params", json.dumps(QUERY))
    assert code == 0 and path.read_bytes() == before
    result = reply["results"][0]["result"]
    assert result["layers"][0]["calculationCrs"] == 3857
    assert not result["issues"] and result["pointReadings"]
