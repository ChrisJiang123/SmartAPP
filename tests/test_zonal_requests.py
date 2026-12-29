"""Archived zonal requests must retain the exact band and reject unrequested scopes."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_change import pair
from test_service import ready
from test_zonal import parcels

BASE = "对比两期遥感影像，第１波段，阈值２０，按地块统计变化面积，地块源 ＥＰＳＧ：４５４７。"
FRONT = "地块源 EPSG:４５４７，２波段，比较两期影像，阈值0.25，按地块统计变化面积。"


@pytest.mark.parametrize(
    ("text", "band", "threshold"),
    [(BASE, 1, 20), (FRONT, 2, 0.25), (FRONT.replace("２波段", "第2层"), 2, 0.25)],
)
def test_K18_03_K07_03_preserve_archived_clause_order(text, band, threshold):
    parsed = parse(text, None, True)
    assert parsed.action == "change"
    assert parsed.query == {"band": band, "threshold": threshold, "source": 4547}


@pytest.mark.parametrize(
    "extra",
    [
        "再做300米缓冲",
        "计算 NDVI",
        "按地块统计平均值",
        "转为GeoPackage",
        "裁切出每个地块",
        "按社区汇总",
        "地块源EPSG:4546",
        "计算投影 EPSG:4546",
        "1波段",
    ],
)
def test_K18_03_K07_03_added_directive_does_not_fall_back(extra):
    with pytest.raises(Issue):
        parse(BASE.rstrip("。") + "，" + extra, None, True)


@pytest.mark.parametrize(
    "code", ["04547", "4547.0", "4547。８", "4547，8", "4547；８", "45 47", "4.547e3", "454"]
)
def test_K18_03_K07_03_never_truncate_declared_source(code):
    with pytest.raises(Issue):
        parse(BASE.replace("４５４７", code), None, True)


def test_K18_03_K07_03_original_band_quote_round_trip(tmp_path):
    path = tmp_path / "统计.smartapp"
    svc = Service(Project(path))
    key = svc.db.create()
    svc.submit(
        key,
        FRONT.replace("２波段", "１ 波段").replace("0.25", "5"),
        [*pair(), parcels([(0, -20, 40, 0)])],
    )
    state = ready(svc, key)
    assert state["current"]["zonal"]["changed"] == 2
    initial = state["current"]["origins"]["band"]
    assert initial == {"source": "user", "quote": "１ 波段", "turn": 1, "value": 1}
    reopened = Service(Project(path))
    reopened.submit(key, "阈值改为4", [])
    second = ready(reopened, key)["current"]
    assert second["zonal"]["changed"] == 3
    assert second["origins"]["band"] == initial
    assert second["origins"]["threshold"]["turn"] == 2
