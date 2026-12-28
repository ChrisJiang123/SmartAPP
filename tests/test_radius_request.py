import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_declared_buffer import school
from test_gis import Q
from test_lineage import run


@pytest.mark.parametrize(
    ("a", "b", "left", "right"),
    [
        ("２ ＫＭ", "３ ＫＭ", 2000, 3000),
        ("０．３公里", "１．５千米", 300, 1500),
        ("半公里", "一公里半", 500, 1500),
        ("２００米", "0.35 km", 200, 350),
        ("1.2万米", "2公里", 12000, 2000),
    ],
)
@pytest.mark.parametrize("join", [" 或者 ", "还是", "／", "或", "、", "和"])
def test_K07_03_K18_02_keep_original_units_and_roles(tmp_path, a, b, left, right, join):
    path = tmp_path / "候选.smartapp"
    svc = Service(Project(path))
    k = svc.db.create()
    ask = run(
        svc,
        k,
        f"源 EPSG:4547，计算投影 EPSG:4526，学校周边 {a}{join}{b} 做缓冲区，按地块统计覆盖面积，按亩输出。",
        school(),
    )
    msg = ask["entries"][-1]
    assert ask["pending"] and ask["current"] is None
    assert msg["options"] == [f"{left}米", f"{right}米"]
    assert msg["optionLabels"] == [a, b]
    svc = Service(Project(path))
    assert run(svc, k, "暂不确定")["entries"][-1]["optionLabels"] == [a, b]
    out = run(svc, k, b)["current"]
    assert out["crs"] == 4526 and out["displayUnit"] == "亩" and out["query"]["radius"] == right
    assert out["origins"]["radius"]["quote"] == b and out["origins"]["radius"]["turn"] == 3
    assert out["origins"]["source"]["turn"] == 1


@pytest.mark.parametrize(
    "phrase", ["缓冲距离为一百", "距离取一百", "缓冲区的半径为一百", "半径：一百", "半径一百"]
)
def test_K07_03_single_executable_unit_is_still_a_question(tmp_path, phrase):
    svc = Service(Project(tmp_path / "单位.smartapp"))
    k = svc.db.create()
    ask = run(svc, k, f"学校周边做缓冲区，{phrase}，按地块统计覆盖面积。", school())
    m = ask["entries"][-1]
    assert not ask["current"] and ask["pending"] and m["options"] == ["100米"]
    assert m["optionLabels"] == ["一百米"]
    assert run(svc, k, "一百米")["current"]["query"]["radius"] == 100


def test_K07_03_ask_units_across_projection_and_invalid_replies(tmp_path):
    app = Service(Project(tmp_path / "分带.smartapp"))
    k = app.db.create()
    ask = run(app, k, "学校周边２缓冲，源 EPSG:4547，面积按公顷显示", school())
    assert ask["pending"] and "计算投影" in ask["entries"][-1]["answer"]
    assert not ask["entries"][-1].get("options")
    step = run(app, k, "EPSG:4526")["entries"][-1]
    assert step["options"] == ["2米", "2000米"] and step["optionLabels"] == ["２米", "２公里"]
    wrong = run(app, k, "90公里")
    assert wrong["pending"] and not wrong["current"]
    out = run(app, k, "２公里")["current"]
    assert out["query"]["radius"] == 2000 and out["query"]["source"] == 4547
    assert out["query"]["epsg"] == 4526 and out["displayUnit"] == "公顷"
    assert out["origins"]["radius"]["quote"] == "２公里"
    assert run(app, k, "改成六万米")["current"] == out


@pytest.mark.parametrize(
    "value",
    [
        "直径200米",
        "周长500米",
        "200米到",
        "半径300米，改为500",
        "半径200米或300米,另用400米",
        "半径2，单位公里",
        "半径未知，暂用500米",
        "半径待核实",
        "半径可能是两百米",
        "半径200米左右",
        "半径0米",
        "0.009米",
        "50.001公里",
        "五十公里半",
        "半径六万米",
        "50001米",
        "2或3米",
        "0米或1米",
        "半径1.2.3米",
    ],
)
def test_K07_03_missing_or_contradictory_values_do_not_generate_choices(value):
    with pytest.raises(Issue):
        parse("学校周边做缓冲区，" + value + "，按地块统计覆盖面积。", None, True)


def test_K03_02_K18_03_buffer_limits_from_archived_template():
    for r in [0.009, 50001]:
        assert execute("gis.buffer", Q | {"radius": r}, school()).error == "params"
        assert (
            execute("gis.buffer_projection", {"source": 4490, "radius": r}, school()).error == "params"
        )
    for r in [0.01, 50000]:
        assert not execute("gis.buffer", Q | {"radius": r}, school()).error
    assert not execute("gis.near", Q | {"radius": 50001}, school()).error
