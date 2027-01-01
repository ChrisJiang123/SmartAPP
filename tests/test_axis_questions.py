"""A single coordinate question must retain the literal point label and the map version."""

import pytest
from sa_agent.point_request import point_request
from sa_agent.work import Service
from sa_tools.project import Project
from test_command_phrases import UTTERANCES
from test_lineage import run
from test_lookup_receipt import alter
from test_project_points import project_points


@pytest.mark.parametrize(
    "phrase,label,axis",
    [
        ("测点001的东坐标是多少米？", "001", "east"),
        ("请查询第1版的点号：Ａ１０北坐标", "Ａ１０", "north"),
        ('查一下点号"北塘  1"的经度是多少度', "北塘  1", "longitude"),
        ("第1版的第1号点纬度多少", "1", "latitude"),
        ("帮我查看测点“南  区”的纬度", "南  区", "latitude"),
    ],
)
def test_K07_06_K07_16_one_axis_phrase(phrase, label, axis):
    params = {"point_id": label, "axis": axis}
    if "第1版" in phrase:
        params["version"] = 1
    assert point_request(phrase) == params


def test_K07_06_K18_03_one_axis_answers_preserve_current_version(tmp_path):
    path = tmp_path / "测点单项.smartapp"
    app, key, first = project_points(path, ("001", "1"))
    east = run(app, key, "测点001的东坐标是多少米")["entries"][-1]
    assert "东坐标" in east["answer"] and "北坐标" not in east["answer"]
    assert f"{first['rows'][0]['east']} 米" in east["answer"] and "EPSG:4547" in east["answer"]
    assert east["pointLookup"]["point"]["id"] == "001"
    second = run(app, key, "转回经纬度")["current"]
    assert second["crs"] == 4490
    old = run(app, key, "第1版的测点1的北坐标是多少")
    assert old["current"] == second
    answer = old["entries"][-1]["answer"]
    assert "第 1 版" in answer and "北坐标" in answer and "东坐标" not in answer
    assert f"{first['rows'][1]['north']} 米" in answer and "EPSG:4547" in answer
    geo = run(app, key, "测点1的纬度是多少")["entries"][-1]
    assert "第 2 版" in geo["answer"] and "经度" not in geo["answer"]
    assert f"纬度是 {second['rows'][1]['north']}°" in geo["answer"]
    assert "EPSG:4490" in geo["answer"] and len(geo["steps"]) == 3
    reopened = Service(Project(path))
    assert reopened.state(key)["entries"][-1] == geo
    lon = run(reopened, key, "第001号点的经度")["entries"][-1]
    assert lon["pointLookup"]["coordinate"] == {"axis": "longitude", "value": second["rows"][0]["east"]}
    assert run(reopened, key, "撤销")["current"] == first
    assert run(reopened, key, "重做")["current"] == second


@pytest.mark.parametrize("command", ["crs.custom", "survey.fit", "survey.helmert"])
def test_K07_06_K18_03_custom_or_source_coordinate_is_named(tmp_path, command):
    app = Service(Project(tmp_path / "位置.smartapp"))
    key = app.db.create()
    make, words = UTTERANCES[command]
    data = run(app, key, words[0], make())["current"]
    row = data["rows"][-1]
    answer = run(app, key, f"点号“{row['id']}”的北坐标")["entries"][-1]["answer"]
    assert f"{row['north']} 米" in answer
    assert ("自定义投影" if command == "crs.custom" else "源点") in answer


def test_K07_16_K18_03_axis_mismatch_and_extra_actions_cannot_modify_result(tmp_path):
    app, key, first = project_points(tmp_path / "轴名.smartapp")
    for phrase in (
        "测点A10的经度是多少",
        "测点A10的东坐标多少度",
        "测点A10的纬度是多少米",
        "测点A10的东坐标和北坐标",
        "测点A10的北坐标是多少，改成500米",
        "测点A10的东坐标，加带号",
        "测点A10的北坐标，转回经纬度",
    ):
        state = run(app, key, phrase)
        entry = state["entries"][-1]
        assert state["current"] == first and state["pending"] is None
        assert "pointLookup" not in entry and "坐标" in entry["answer"]
    second = run(app, key, "转回经纬度")["current"]
    wrong = run(app, key, "测点A10的东坐标多少米")
    assert wrong["current"] == second and "投影" in wrong["entries"][-1]["answer"]


@pytest.mark.parametrize("change", ["lost", "axis", "value"])
def test_K07_06_K18_03_reopen_requires_original_axis_receipt(tmp_path, change):
    path = tmp_path / "重开.smartapp"
    app, key, first = project_points(path)
    run(app, key, "测点A10的东坐标")

    def edit(entry):
        if change == "lost":
            del entry["lookupStamp"]
        elif change == "axis":
            entry["pointLookup"]["coordinate"]["axis"] = "north"
        else:
            entry["pointLookup"]["coordinate"]["value"] += 1

    alter(app, key, edit)
    state = Service(Project(path)).state(key, strict_result=True)
    assert state["current"] == first
    entry = state["entries"][-1]
    assert "pointLookup" not in entry and "重新询问" in entry["answer"]
