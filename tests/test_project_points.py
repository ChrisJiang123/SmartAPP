"""Locate a measured point by its literal label without changing its version."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_command_phrases import UTTERANCES
from test_lineage import run
from test_projection import points


def labelled_points(*names):
    files = points()
    data = json.loads(files[0].content)
    for name, feature in zip(names, data["features"], strict=True):
        feature["id"] = name
    files[0].content = json.dumps(data)
    return files


def project_points(path, names=("A10", "B20")):
    app = Service(Project(path))
    key = app.db.create()
    result = run(app, key, "请将点表投影至EPSG：4547", labelled_points(*names))["current"]
    return app, key, result


@pytest.mark.parametrize(
    "command", ["crs.project", "crs.custom", "crs.geographic", "crs.utm", "survey.fit", "survey.helmert"]
)
def test_K03_01_K07_06_read_versioned_points(tmp_path, command):
    app = Service(Project(tmp_path / "点号.smartapp"))
    key = app.db.create()
    make, words = UTTERANCES[command]
    first = run(app, key, words[0], make())["current"]
    ref = ProjectRef(app.db.path, key)
    info = describe("project.points")
    assert info["inputs"] == ["project"] and not info["modifies"]
    count = execute("project.points", {}, [], workspace=ref)
    assert count.outcome == "unchanged" and not count.error
    assert count.result["count"] == len(first["rows"]) and "point" not in count.result
    for row in (first["rows"][0], first["rows"][-1]):
        report = execute("project.points", {"point_id": row["id"]}, [], workspace=ref)
        assert not report.error and report.outcome == "unchanged"
        result = report.result
        assert result["point"] == {key: row[key] for key in ("id", "east", "north")}
        assert result["version"] == 1 and result["crs"] == first["crs"]
        assert result["unit"] == first.get("unit", "m")
        assert result["analysis"] == first["analysis"]
    assert app.db.read(key)["current"] == first


@pytest.mark.parametrize(
    "names,phrase,expected",
    [
        (("001", "1"), "定位点号 001", "001"),
        (("001", "1"), "第1号点在哪？", "1"),
        (("a10", "A10"), "测点A10在哪里", "A10"),
        (("Ａ１０", "A10"), "帮我定位测点Ａ１０", "Ａ１０"),
        (("A 10", "A10"), "定位点号“A 10”", "A 10"),
        (("A-1.7", "A-1.8"), "在图上找一下测点 A-1.7", "A-1.7"),
    ],
)
def test_K07_06_K07_16_exact_label_including_width_and_leading_zeros(tmp_path, names, phrase, expected):
    app, key, first = project_points(tmp_path / "精确定位.smartapp", names)
    state = run(app, key, phrase)
    entry = state["entries"][-1]
    assert state["current"] == first and state["pending"] is None
    assert entry["pointLookup"]["point"]["id"] == expected
    assert expected in entry["answer"] and "第 1 版" in entry["answer"]
    assert "东" in entry["answer"] and "北" in entry["answer"] and "米" in entry["answer"]
    assert len(entry["steps"]) == 3


def test_K03_06_K07_06_exact_lookup_in_cli_chat_and_after_undo(tmp_path):
    folder = tmp_path / "版本.smartapp"
    app, key, first = project_points(folder)
    second = run(app, key, "加带号")["current"]
    assert second["rows"][0]["east"] != first["rows"][0]["east"]
    selected = run(app, key, "定位第1版的测点A10")
    assert selected["current"] == second
    lookup = selected["entries"][-1]["pointLookup"]
    assert lookup["point"]["east"] == first["rows"][0]["east"]
    code, reply = invoke(
        "project.points",
        "--params",
        '{"point_id":"A10","version":1}',
        "--project",
        str(folder),
        "--chat",
        key,
    )
    assert code == 0 and reply["results"][0]["result"] == lookup
    assert run(app, key, "撤销")["current"] == first
    reopened = Service(Project(folder))
    assert run(reopened, key, "测点A10在哪")["entries"][-1]["pointLookup"] == lookup
    assert run(reopened, key, "重做")["current"] == second


@pytest.mark.parametrize("value", ["", " ", True, 0, "A\n10", " 001"])
def test_K03_02_validate_original_id_before_reading_project(value):
    assert execute("project.points", {"point_id": value}, []).error == "params"


def test_K07_06_unknown_number_does_not_become_a_distance(tmp_path):
    app, key, first = project_points(tmp_path / "未找到.smartapp", ("A10", "010"))
    for word in ("定位点号10", "测点a10在哪", "定位测点Ａ１０"):
        state = run(app, key, word)
        entry = state["entries"][-1]
        assert "点号" in entry["answer"] and "米" not in entry["answer"] and "pointLookup" not in entry
        assert state["current"] == first


def test_K07_06_K07_16_wrong_scope_or_compound_instruction_never_edits(tmp_path):
    app = Service(Project(tmp_path / "范围.smartapp"))
    key = app.db.create()
    empty = run(app, key, "定位点号 0")
    assert "点表" in empty["entries"][-1]["answer"] and not empty["current"]
    source, words = UTTERANCES["gis.near"]
    first = run(app, key, words[0], source())["current"]
    wrong = run(app, key, "测点0在哪")
    assert wrong["current"] == first and "点表" in wrong["entries"][-1]["answer"]
    for phrase in ("定位点号1，改为500米", "定位测点 0 和 1", "定位点号A 10", "定位点号001并删除"):
        reply = run(app, key, phrase)
        assert reply["current"] == first and "pointLookup" not in reply["entries"][-1]
        assert "点号" in reply["entries"][-1]["answer"]
    fresh = run(app, key, "定位点号 0", points())
    assert fresh["current"] == first and "附件" in fresh["entries"][-1]["answer"]


def test_K07_06_K07_16_non_ascii_id_kept_in_quotes(tmp_path):
    app, key, first = project_points(tmp_path / "原名.smartapp", ("北塘１", "北塘1"))
    state = run(app, key, "定位点号“北塘１”")
    assert state["current"] == first
    assert state["entries"][-1]["pointLookup"]["point"]["id"] == "北塘１"
