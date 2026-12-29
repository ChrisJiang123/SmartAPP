"""Keep the radius and display-unit revision contracts on a single parser."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_lineage import run
from test_uncovered import dataset

from tools import replay_migrated


@pytest.mark.parametrize(
    "text,radius,unit",
    [
        ("把刚才的半径改为25米。其他条件不变。重新统计导出成果。", 25, "亩"),
        ("改到一百米导出成果包", 100, "亩"),
        ("半径改为0.2公里。并导出ZIP", 200, "亩"),
        ("按公顷显示并导出成果", 10, "公顷"),
        ("面积换算成ＫＭ²。重新计算。导出成果包", 10, "平方公里"),
        ("改回平方米导出", 10, "平方米"),
    ],
)
def test_K18_03_K03_04_single_revision_with_explicit_export(tmp_path, text, radius, unit):
    app = Service(Project(tmp_path / "面积核查.smartapp"))
    key = app.db.create()
    first = run(app, key, "半径10米缓冲区，面积按亩显示", dataset())["current"]
    state = run(app, key, text)
    entry = state["entries"][-1]
    result = state["current"]
    assert result["version"] == 2 and result["query"]["radius"] == radius
    assert result["displayUnit"] == unit and entry["bufferBundle"]["version"] == 2
    assert result["dataset"] == first["dataset"]
    assert run(app, key, "撤销")["current"] == first
    assert run(app, key, "重做")["current"] == result
    assert run(app, key, "核对本次对话")["entries"][-1]["audit"]["archiveReferences"] == 1


@pytest.mark.parametrize(
    "text",
    [
        "半径改为25米。不要导出",
        "改成50米。改成80米导出",
        "面积改成亩导出后发给他",
        "改成50米。先改投影导出成果",
        "改成5 0米导出",
        "改为亩并导出两份",
        "改为公顷导出到桌面",
        "调整为100米，另存为文件",
    ],
)
def test_K03_05_K18_03_reject_extra_targets_and_conflicts(text):
    from sa_agent.revision import parse_change

    with pytest.raises(ValueError):
        parse_change(text)
    with pytest.raises(Issue):
        parse(text, {"radius": 10, "unit": "m", "export_uncovered": False, "side": "all", "title": "甲"})


def test_K18_03_pinned_single_change_suite():
    suite = replay_migrated.SUITES["test_core_revision.py"]
    assert suite.digest == "4e72499c7ed5eb0f32f1bd70d4d853d5b85e7dd65670767a34fb5010dfda5d27"
