"""Area units cannot be applied as a length in a later turn."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_declared_buffer import school
from test_lineage import run


@pytest.mark.parametrize(
    "text",
    [
        "面积改为一百米",
        "把覆盖面积改成三百米",
        "面积调到0.25公里",
        "把面积换成500m",
        "面积为50米",
        "地块的面积调整为300米",
        "面积改为10米，其他不变",
        "面积改用半公里",
        "面积是100米",
        "覆盖面积设为１公里",
        "面积改为亩，半径改为50米",
        "半径改为50米，面积改成亩",
        "面积改成5亩",
        "面积改用公顷，别改其他但改写文件",
    ],
)
def test_K18_03_K07_03_area_never_provides_distance(text):
    for old in [
        None,
        {"radius": 250, "side": "east", "unit": "m", "title": "甲"},
        {"radius": 250, "side": "east", "unit": "m", "title": "甲", "area_unit": "亩"},
    ]:
        with pytest.raises(Issue):
            parse(text, old)


def test_K18_03_K03_04_area_error_keeps_history(tmp_path):
    s = Service(Project(tmp_path / "单位.smartapp"))
    k = s.db.create()
    original = run(s, k, "学校周边300米缓冲，面积按亩显示", school())["current"]
    state = run(s, k, "面积改为一百米")
    assert state["current"] == original
    assert "长度" in state["entries"][-1]["answer"]
    assert run(s, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 1
    result = run(s, k, "半径改为一百米")["current"]
    assert result["version"] == 2 and result["query"]["radius"] == 100
    assert result["displayUnit"] == "亩"
    assert run(s, k, "撤销")["current"] == original


@pytest.mark.parametrize("distance", ["100米", "三百米", "半公里", "0.5 km"])
def test_K18_03_single_length_needs_a_target_after_completed_buffer(tmp_path, distance):
    svc = Service(Project(tmp_path / "距离.smartapp"))
    k = svc.db.create()
    result = run(svc, k, "学校周边300米缓冲", school())["current"]
    refused = run(svc, k, distance)
    assert refused["current"] == result
    assert "半径" in refused["entries"][-1]["answer"]
    assert run(svc, k, "改成" + distance)["current"]["version"] == 2
