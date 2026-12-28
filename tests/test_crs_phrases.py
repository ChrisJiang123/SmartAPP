"""Independent dialogue examples for the supported CGCS2000 point operations."""

import pytest
from pyproj import CRS
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_crs.points import projected_code
from sa_spec.models import Issue
from sa_tools.project import Project
from test_csv_points import table
from test_projection import points
from test_service import ready

# Expected EPSG numbers come from the registered zones, not the phrase parser.
PHRASES = {
    4547: [
        "转成 EPSG:4547",
        "请将这批测点投影至 EPSG：4547",
        "转换到epsg4547",
        "转换为 EPSG 4547",
        "帮我把点表转到 EPSG:4547。",
        "目标坐标系是 EPSG:4547",
        "用 EPSG:4547",
        "ＣＧＣＳ２０００ 三度带 １１４°",
        "2000 三度带，中央经线为114度",
        "投影到国家2000坐标系3度带114度，不加带号",
        "三度带中央经线114°",
        "把这些点位换成三度带114度",
        "CGCS2000三度带第38带，不带带号",
        "坐标转成2000三度带第三十八带，不加带号",
        "2000 三度带一百一十四度",
        "CGCS2000三度分带，中央子午线114°",
        "请把这份点表转换为2000三度带东经114度",
        "用2000三度带中央经线114度，去掉带号",
        "改成EPSG:4547，不加带号",
    ],
    4526: [
        "EPSG:4526",
        "帮我转为 EPSG 4526",
        "目标投影 EPSG：4526",
        "改为EPSG:4526，加带号",
        "测点转为CGCS2000三度带中央经线114°，加带号",
        "用三度带第38带，带上带号",
        "国家2000三度带114度，带带号",
        "这批坐标转成 2000 三度带 114 度，加上带号",
        "3度带38带加带号",
        "转换到三度带中央经线一百一十四度，保留带号",
    ],
    4546: ["EPSG:4546", "国家2000三度带111度", "坐标转换成三度带第37带，不加带号"],
    4527: ["CGCS2000 3 度带 117° 加带号", "投影到EPSG 4527", "采用三度带第三十九带，加带号"],
    4534: ["CGCS2000三度带中央经线75度", "转为 EPSG:4534"],
    4533: ["EPSG:4533", "三度带第45带，加带号"],
    4490: [
        "反算经纬度",
        "请帮我转回经纬度",
        "转成EPSG:4490",
        "地理坐标",
        "转换到经纬度坐标",
        "测点转成2000经纬度",
        "改成CGCS2000经度纬度",
        "帮我把这批点表反算为经纬度",
        "点数据换成国家2000坐标系经纬度",
        "还原为经纬度",
        "用 EPSG 4490",
        "EPSG：4490",
    ],
    "ask_crs": ["2000坐标", "转到CGCS2000", "转成国家2000坐标系", "这批坐标转成2000坐标"],
    "ask_meridian": [
        "三度带",
        "CGCS2000三度带",
        "转成2000三度带，加带号",
        "请把点表投影到三度带",
        "转换成国家2000坐标系3度带坐标",
        "采用2000三度分带",
        "转成三度带不加带号",
    ],
}
EXAMPLES = [(phrase, expected) for expected, phrases in PHRASES.items() for phrase in phrases]


@pytest.mark.parametrize(("phrase", "expected"), EXAMPLES)
def test_K02_01_crs_vocabulary(phrase, expected):
    plan = parse(phrase, None, True)
    if isinstance(expected, str):
        assert plan.action == expected
    elif expected == 4490:
        assert plan.action == "geographic" and plan.query["target"] == expected
    else:
        assert plan.action == "project"
        assert projected_code(plan.query["meridian"], plan.query["prefix"]) == expected


def test_K02_01_registered_zone_dictionary():
    assert len({p for p, _ in EXAMPLES}) == len(EXAMPLES) >= 60
    for epsg in range(4513, 4555):
        info = CRS.from_epsg(epsg)
        lon = next(p.value for p in info.coordinate_operation.params if "longitude" in p.name.lower())
        east = next(p.value for p in info.coordinate_operation.params if "easting" in p.name.lower())
        q = parse(f"转到EPSG:{epsg}", None, True).query
        assert q["meridian"] == lon and q["prefix"] == (east > 1000000)


@pytest.mark.parametrize(
    "text",
    [
        "EPSG:999999",
        "EPSG:4547，加带号",
        "EPSG:4526，去掉带号",
        "EPSG:4490，加带号",
        "EPSG:4326",
        "转成 EPSG:3857",
        "EPSG:04547",
        "3度带46带",
        "3度带24带",
        "三度带115°",
        "三度带一百二度",
        "三度带西经114度",
        "EPSG:4547再转成EPSG:4526",
        "EPSG:4547，删除原图",
        "输入坐标系EPSG:4547",
        "EPSG:4547，EPSG:4490",
        "EPSG:4547，半径500米",
    ],
)
def test_K07_03_reject_conflicting_requests(text):
    with pytest.raises(Issue):
        parse(text, None, True)


def test_K07_03_source_answer_is_distinct_from_target(tmp_path):
    svc = Service(Project(tmp_path / "来源.smartapp"))
    key = svc.db.create()
    svc.submit(key, "转到EPSG:4526", [table("id,E,N\n1,500000,3320113.397845")])
    assert ready(svc, key)["entries"][-1]["choiceKind"] == "source_epsg"
    svc.submit(key, "EPSG:4547", [])
    result = ready(svc, key)["current"]
    assert result["sourceCrs"] == 4547 and result["crs"] == 4526
    svc.submit(key, "EPSG:4547", [])
    assert ready(svc, key)["current"]["crs"] == 4547


def test_K07_03_correct_invalid_target(tmp_path):
    svc = Service(Project(tmp_path / "编号.smartapp"))
    key = svc.db.create()
    svc.submit(key, "把点表转为 EPSG:999999", points())
    state = ready(svc, key)
    assert state["current"] is None and state["pending"] and "EPSG" in state["entries"][-1]["answer"]
    svc.submit(key, "EPSG:4526", [])
    assert ready(svc, key)["current"]["crs"] == 4526
