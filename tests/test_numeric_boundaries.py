"""Never build an EPSG, a band or a threshold by joining separated numbers."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_change import pair
from test_lineage import run


@pytest.mark.parametrize(
    "text",
    [
        "转到EPSG:45 47",
        "转成ＥＰＳＧ：４ ４９０",
        "目标坐标系EPSG 32\t650",
        "源EPSG:45 47，学校周边100米缓冲",
        "转为UTM 5 0N",
        "转成 2000 三度带 1 14 度",
        "转成 2000 六度带，第1 9带",
        "三度带 11 4°",
        "用WGS8 4 UTM 50N",
        "比较两期影像，第1波段，阈值1 0",
        "比较两期影像，第1波段，阈值0 . 5",
        "比较两期影像，第1 2波段，阈值5",
        "红光第1 2层和近红外第3层，计算植被指数",
        "用B0 4和B08计算植被指数",
        "查看第1 2版来源",
        "计算七参数，源EPSG:45 47，参考EPSG:32650，位置矢量法，椭球高",
        "两期影像变化按地块统计，第1波段，阈值1，地块源EPSG:45 47",
    ],
)
def test_K02_02_K07_03_no_joining_broken_numbers(text):
    with pytest.raises(Issue):
        parse(text, None)


@pytest.mark.parametrize(
    "text",
    [
        "CGCS2000 3 度带 117° 加带号",
        "转换到 CGCS2000 6 度分带第 20 带，带上带号",
        "检查控制点和检查点的测绘误差，EPSG 4547 1985 国家高程基准",
        "转成 WGS 84 UTM 50N",
        "计算七参数，源 EPSG 4547，参考 EPSG 32650，位置矢量法，椭球高",
        "比较两期影像，第 1 波段，阈值 0.5",
    ],
)
def test_K02_02_separate_fields_are_not_broken_numbers(text):
    assert parse(text, None, True).action in ("project", "survey", "utm", "change")


def test_K07_03_no_partial_threshold_revision(tmp_path):
    svc = Service(Project(tmp_path / "阈值.smartapp"))
    k = svc.db.create()
    first = run(svc, k, "比较两期影像，第1波段，阈值5", pair())["current"]
    for text in ("阈值改为1 0", "阈值设为2 .5", "阈值取1. 2"):
        state = run(svc, k, text)
        assert state["current"] == first and "数字" in state["entries"][-1]["answer"]
    title = run(svc, k, "把标题改成项目1 02期")["current"]
    assert title["version"] == 2 and title["query"]["title"] == "项目1 02期"
    assert run(svc, k, "阈值改成10")["current"]["version"] == 3


def test_K07_03_threshold_correction_preserves_pending_band(tmp_path):
    svc = Service(Project(tmp_path / "预检.smartapp"))
    k = svc.db.create()
    assert run(svc, k, "核对两期影像第1波段", pair())["pending"]
    broken = run(svc, k, "阈值取1 0")
    assert broken["pending"] and not broken["current"]
    valid = run(svc, k, "阈值取5")["current"]
    assert valid["version"] == 1 and valid["count"] == 2
    assert valid["origins"]["band"]["turn"] == 1
    assert valid["origins"]["threshold"]["turn"] == 3
