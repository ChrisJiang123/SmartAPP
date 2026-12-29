"""Do not merge projection numbers with each other or a datum's year."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_csv_points import table
from test_lineage import run
from test_survey import survey_points

GOAL = "检查控制点和检查点的测绘误差，"
DATUM = "1985 国家高程基准"


@pytest.mark.parametrize(
    "label",
    [
        "EPSG:4547，",
        "EPSG 4547 ",
        "共同投影 ＥＰＳＧ ： ４５４７ 和",
        "EPSG:4547、",
        "坐标系：epsg4547；",
    ],
)
def test_K18_03_K02_02_height_year_is_not_epsg(tmp_path, label):
    svc = Service(Project(tmp_path / "点表.smartapp"))
    k = svc.db.create()
    text = GOAL + label + DATUM
    current = run(svc, k, text, [table(survey_points())])["current"]
    assert current["query"]["epsg"] == 4547 and current["query"]["datum"] == DATUM
    evidence = current["origins"]
    for field in ["epsg", "datum"]:
        assert evidence[field]["source"] == "user" and evidence[field]["quote"] in text
    assert "1985" not in evidence["epsg"]["quote"]
    assert evidence["datum"]["quote"] == DATUM
    assert run(svc, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 1


@pytest.mark.parametrize(
    "label",
    [
        "EPSG:",
        "EPSG:454",
        "EPSG:04547",
        "EPSG:4547000",
        "EPSG:4547.8",
        "EPSG:4547. 5",
        "平面投影 EPSG:4547.0",
        "ＥＰＳＧ：４５ ４７",
        "投影：4526",
        "坐标系是4526",
        "计算投影：",
        "EPSG:4547B",
        "EPSG:4547e1",
        "EPSG:4547 e+1",
        "EPSG:4547 m",
        "EPSG:4547/",
        "EPSG:4547 转为 4526",
        "EPSG:4547米",
        "EPSG:4547，EPSG:",
        "EPSG:4547，EPSG:4547",
        "EPSG:4547，坐标系是4526",
        "EPSG:4547:4526",
        "EPSG:4547+4526",
        "EPSG:4547/4526",
        "EPSG:4547 或 4526",
        "EPSG:4547，4526",
        "4526、EPSG:4547",
        "EPSG:4,547",
        "EPSG:45，47",
        "检查 EPSG:4547.25 的源和参考坐标",
        "EPSG:45471985国家高程基准",
        "EPSG:45\t47",
        "EPSG:454 7",
        "EPSG:4 547",
    ],
)
def test_K18_03_K02_02_decline_broken_code(label):
    for tail in ["", "，椭球高", "；" + DATUM]:
        with pytest.raises(Issue):
            parse(GOAL + label + tail, None, True)


def test_K18_03_K02_02_followup_keeps_unresolved_survey(tmp_path):
    svc = Service(Project(tmp_path / "补答.smartapp"))
    k = svc.db.create()
    assert run(svc, k, "检查点残差", [table(survey_points())])["pending"]
    refused = run(svc, k, GOAL + "EPSG:45 47，椭球高")
    assert not refused["current"] and refused["pending"]
    fixed = run(svc, k, GOAL + "EPSG:4547 " + DATUM)["current"]
    assert fixed["version"] == 1 and fixed["origins"]["epsg"]["turn"] == 3
