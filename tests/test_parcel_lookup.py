"""A map outline, a search hit and the rows of a buffer report are distinct."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_gis import files
from test_lineage import run
from test_project_points import labelled_points

NEAR = "离水源500米以内的地块有哪些"
BUFFER = "半径800米缓冲区"


def shapes(labels):
    inputs = files()
    raw = json.loads(inputs[1].content)
    for feature, label in zip(raw["features"], labels, strict=True):
        feature["id"] = label
    inputs[1].content = json.dumps(raw)
    return inputs


def mapped(path, question=NEAR, labels=("0", "1", "2")):
    app = Service(Project(path))
    key = app.db.create()
    result = run(app, key, question, shapes(labels))["current"]
    assert result["version"] == 1
    return app, key, result


def parcel(app, key, **params):
    return execute("project.parcels", params, [], workspace=ProjectRef(app.db.path, key))


@pytest.mark.parametrize(
    "text,identifier,hit",
    [
        ("定位地块0", "0", True),
        ("帮我在图上找到地块 0", "0", True),
        ("第1版的地块编号0在哪", "0", True),
        ("地块1入选了吗", "1", False),
        ("标出第1版的地块“2”", "2", False),
    ],
)
def test_K02_04_K03_01_K03_06_K07_06_registered_parcel_in_its_saved_version(
    tmp_path, text, identifier, hit
):
    folder = tmp_path / "水源.smartapp"
    app, key, first = mapped(folder)
    description = describe("project.parcels")
    assert description["inputs"] == ["project"] and not description["modifies"]
    params = {"parcel_id": identifier}
    answer = parcel(app, key, **params)
    assert not answer.error and answer.outcome == "unchanged"
    # Only the 100 m square at a distance of exactly 500 m was selected.
    expected = {"id": identifier, "analysis": "near", "version": 1, "hit": hit, "crs": 4547}
    if hit:
        expected["row"] = {"id": "0", "area": 10000, "distance": 500}
    assert answer.result == expected
    code, out = invoke(
        "project.parcels", "--project", str(folder), "--chat", key, "--params", json.dumps(params)
    )
    assert code == 0 and out["results"][0]["result"] == expected
    state = run(app, key, text)
    entry = state["entries"][-1]
    assert state["current"] == first and state["pending"] is None
    assert entry["parcelLookup"] == expected and len(entry["steps"]) == 3
    assert f"地块“{identifier}”" in entry["answer"]
    if hit:
        assert "入选" in entry["answer"] and "500" in entry["answer"]
    else:
        assert "未入选" in entry["answer"] and "米" not in entry["answer"]


@pytest.mark.parametrize("label", ["A  10", "Ａ１０", "0001", "甲区  03", "a.1/2", "500", "10 米"])
def test_K07_06_K07_16_exact_parcel_label_instead_of_distance(tmp_path, label):
    app, key, first = mapped(tmp_path / "编号.smartapp", labels=(label, "1", "A10"))
    state = run(app, key, f"地块“{label}”在哪里")
    assert state["entries"][-1]["parcelLookup"]["id"] == label
    assert state["current"] == first
    for query in (
        "定位地块01",
        "定位地块A 10",
        "定位地块0，改为800米",
        "定位地块1和2",
        "标出地块“,“并删除地块1",
    ):
        miss = run(app, key, query)
        assert miss["current"] == first and "parcelLookup" not in miss["entries"][-1]
        assert "编号" in miss["entries"][-1]["answer"]


def test_K07_06_K01_04_buffer_keeps_a_record_even_without_coverage(tmp_path):
    app, key, first = mapped(tmp_path / "地块覆盖.smartapp", BUFFER)
    for id_, expected in [("0", 10000), ("2", 0)]:
        entry = run(app, key, "定位地块" + id_)["entries"][-1]
        lookup = entry["parcelLookup"]
        assert lookup["row"]["covered"] == expected and lookup["row"]["remaining"] == 10000 - expected
        assert lookup["hit"] is bool(expected)
        assert "覆盖" in entry["answer"] and "平方米" in entry["answer"]
    second = run(app, key, "半径改成 400 米")["current"]
    assert second["version"] == 2
    reopened = Service(Project(app.db.path.parent))
    old = run(reopened, key, "查看第1版的地块0")
    assert old["entries"][-1]["parcelLookup"]["row"] == first["rows"][0]
    assert old["current"] == second
    assert run(reopened, key, "撤销")["current"] == first
    assert run(reopened, key, "重做")["current"] == second


@pytest.mark.parametrize("label", [None, 1, False, "", " 1", "1 ", "A\nB", "A" * 81])
def test_K03_02_require_one_literal_identifier(label):
    assert execute("project.parcels", {"parcel_id": label}, []).error == "params"


def test_K03_01_K07_06_wrong_scope_or_files_do_not_modify_a_result(tmp_path):
    app, key, first = mapped(tmp_path / "范围.smartapp")
    assert parcel(app, key, parcel_id="00").error == "parcel_missing"
    assert parcel(app, key, parcel_id="0", version=2).error == "version_missing"
    wrong = run(app, key, "定位地块0", files())
    assert wrong["current"] == first and "附件" in wrong["entries"][-1]["answer"]
    fresh = app.db.create()
    empty = run(app, fresh, "定位地块0")
    assert "地块" in empty["entries"][-1]["answer"] and empty["current"] is None
    point = run(app, fresh, "请将点表投影至EPSG：4547", labelled_points("0", "1"))["current"]
    assert point
    lookup = run(app, fresh, "定位地块0")
    assert lookup["current"] == point and "地块" in lookup["entries"][-1]["answer"]
    assert "parcelLookup" not in lookup["entries"][-1]
