"""Keep the requested scope when parsing already supported and conflicting clauses."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_change import pair
from test_declared_buffer import school
from test_lineage import run
from test_ndvi import scene
from test_zonal import parcels

SUPPORTED = [
    ["比较两期影像，第 2 波段，阈值 4，增加和减少都按绝对差统计", "raster"],
    ["比较两期影像，第 2 波段，阈值 4，无效像元不计入变化面积", "raster"],
    ["比较两期影像，第 2 波段，阈值 4，不把无效像元计入变化面积", "raster"],
    ["比较两期影像，第 2 波段，阈值 4，不计入无效像元", "raster"],
    ["比较两期影像，第 2 波段，阈值 4，只统计共同有效像元", "raster"],
    [
        "比较两期影像，第 2 波段，阈值 4，按地块统计变化面积，地块源 EPSG:4547，列出无效像元数",
        "raster_zonal",
    ],
    ["给学校做 300 米缓冲，按地块统计，分别计算覆盖面积和未覆盖面积", "vector"],
    ["给学校做 300 米缓冲，按地块统计，按平面面积计算，按公顷输出", "vector"],
    ["点表测绘精度检查，EPSG:4547，椭球高", "survey"],
]
CONFLICTS = [
    ["比较两期影像，第 2 波段，阈值 4，只统计减少的像元", "减少", "绝对差"],
    ["比较两期影像，第 2 波段，阈值 4，仅保留上升的像素", "上升", "绝对差"],
    ["比较两期影像，第 2 波段，阈值 4，单独计算增加的面积", "增加", "绝对差"],
    ["比较两期影像，第 2 波段，阈值 4，只算数值降低的像元", "降低", "绝对差"],
    ["比较两期影像，第 2 波段，阈值 4，统计减少的像元", "减少", "绝对差"],
    [
        "比较两期影像，第 2 波段，阈值 4，按地块统计变化面积，地块源 EPSG:4547，只统计下降的像元",
        "下降",
        "绝对差",
    ],
    [
        "比较两期影像，第 2 波段，阈值 4，按地块统计变化面积，地块源 EPSG:4547，仅看正向变化",
        "正向",
        "绝对差",
    ],
    ["比较两期影像，第 2 波段，阈值 4，把无效像元也算进变化面积", "无效像元", "共同有效"],
    ["比较两期影像，第 2 波段，阈值 4，将无效像素一并计入", "无效像素", "共同有效"],
    ["比较两期影像，第 2 波段，阈值 4，无效值也作为变化", "无效值", "共同有效"],
    ["比较两期影像，第 2 波段，阈值 4，无效像元算作变化", "无效像元", "共同有效"],
    ["比较两期影像，第 2 波段，阈值 4，变化面积包含 NoData 像元", "nodata", "共同有效"],
    [
        "比较两期影像，第 2 波段，阈值 4，按地块统计变化面积，地块源 EPSG:4547，把无效像元也纳入统计",
        "无效像元",
        "共同有效",
    ],
    ["给学校做 300 米缓冲，按地块统计，改用椭球面积", "椭球面积", "平面面积"],
    ["给学校做 300 米缓冲，按地块统计，按椭球面计算面积", "椭球面", "平面面积"],
    ["给学校做 300 米缓冲，按地块统计，输出测地线面积", "测地线面积", "平面面积"],
    ["给学校做 300 米缓冲，按地块统计，使用椭球面量算地块面积", "椭球面", "平面面积"],
    ["给学校做 300 米缓冲，按地块统计，但是别算覆盖面积", "别算", "覆盖面积"],
    ["给学校做 300 米缓冲，按地块统计，不再统计地块的未覆盖面积", "不再统计", "覆盖面积"],
    ["给学校做 300 米缓冲，按地块统计，覆盖面积就不算了", "不算", "覆盖面积"],
    ["给学校做 300 米缓冲，按地块统计，省略覆盖面积", "省略", "覆盖面积"],
    ["给学校做 300 米缓冲，按地块统计，别统计面积", "别统计", "覆盖面积"],
]
UNSUPPORTED = [
    "计算 NDVI，第 4 波段为近红外，第 4 波段为红光",
    "计算 NDVI，第 1 波段是红光，第 2 波段是近红外，按地块统计",
    "计算 NDVI，第 1 波段不是红光，第 2 波段为近红外",
    "在洪山区合并重叠区域，给学校做 300 米缓冲，按地块统计，",
    "给学校做 300 米缓冲，按地块统计，仅导出未覆盖区域图层",
    "给学校做 300 米缓冲，按地块统计，导出未覆盖区域图层为 GeoJSON",
    "给学校做 300 米缓冲，按地块统计，合并重叠区域，按社区统计",
    "给学校做 300 米缓冲，按地块统计，统计共同有效区域的面积",
    "比较两期影像，第 2 波段，阈值 4，合并重叠区域",
    "给学校做 300 米缓冲，按地块统计，导出未覆盖区域图层，仅限江汉区",
    "比较两期影像，第 2 波段，阈值 4，按地块统计共同有效区域的变化面积，地块源 EPSG:4547，限青山区",
    "比较两期影像，第 2 波段，阈值 4，按地块统计指定区域的变化面积，地块源 EPSG:4547",
    "比较两期影像，第 2 波段，阈值 4，按地块统计共同有效区域的变化面积，地块源 EPSG:4547，只统计水体",
]


def images():
    a = scene(red=[[10, 10, 10, 10], [10, 10, 10, -99]], nir=[[1] * 4] * 2)
    b = scene(red=[[14, 6, -99, 10], [16, 3, 10, 10]], nir=[[1] * 4] * 2)
    b.name = "后期.tif"
    return [a, b]


@pytest.mark.parametrize("words,kind", SUPPORTED)
def test_K18_03_K07_03_keep_the_requested_metric(words, kind, tmp_path):
    plan = parse(words, None, True)
    if kind == "survey":
        assert plan.action == "survey"
        return
    app = Service(Project(tmp_path / "计划.smartapp"))
    key = app.db.create()
    if kind == "vector":
        assert plan.action == "buffer"
        measure = run(app, key, words, school())["current"]
        assert measure["query"]["radius"] == 300
        assert measure["covered"] == 10000 and measure["remaining"] == 0
        if "公顷" in words:
            assert measure["displayUnit"] == "公顷" and measure["displayArea"] == 1
        else:
            assert "area_unit" not in plan.query and measure["mu"] == 15
        assert measure["rows"] and "covered" in measure["rows"][0] and "remaining" in measure["rows"][0]
    else:
        docs = images()
        if kind == "raster_zonal":
            docs.append(parcels([(0, -20, 40, 0)]))
        current = run(app, key, words, docs)["current"]
        assert current["query"]["band"] == 2 and current["query"]["threshold"] == 4
        s = current["stats"]
        assert s["increase"] == s["decrease"] == 2 and s["invalid"] == 2
        if kind == "raster_zonal":
            assert current["zonal"]["inside"]["nodata"] == 2


@pytest.mark.parametrize("words,term,reason", CONFLICTS)
def test_K18_03_K07_03_name_the_conflict_and_keep_version(words, term, reason, tmp_path):
    with pytest.raises(Issue):
        parse(words, None, True)
    app = Service(Project(tmp_path / "已计算.smartapp"))
    key = app.db.create()
    old = run(app, key, "比较两期影像，第1波段，阈值5", pair())["current"]
    state = run(app, key, words)
    assert state["current"] == old
    entry = state["entries"][-1]
    assert term in entry["answer"].lower() and reason in entry["answer"] and not entry.get("options")


@pytest.mark.parametrize("words", UNSUPPORTED)
def test_K18_03_K07_03_no_scope_lost_when_removing_an_acknowledged_clause(words):
    with pytest.raises(Issue):
        parse(words, None, True)


def test_K18_03_K07_03_name_both_change_conflicts_without_producing_output(tmp_path):
    app = Service(Project(tmp_path / "条件.smartapp"))
    state = run(
        app,
        app.db.create(),
        "比较两期影像，第 2 波段，阈值 4，只统计增加的像元，无效像元也算入变化面积",
        images(),
    )
    assert not state["current"]
    answer = state["entries"][-1]["answer"]
    assert all(k in answer for k in ["增加", "无效像元", "共同有效", "绝对差"])


@pytest.mark.parametrize("link", ["为", "是", "：", ":"])
def test_K07_03_band_before_role_keeps_original_quote(link):
    from sa_agent.raster_origins import band_origins

    labels = {"nir_band": f"第 5 波段{link}近红外", "red_band": f"第 2 波段{link}红光"}
    phrase = "计算 NDVI，" + "，".join(labels.values()) + "。"
    plan = parse(phrase, None, True)
    assert plan.action == "ndvi" and plan.query == {"nir_band": 5, "red_band": 2}
    records = band_origins(plan.query, [phrase], {}, [{"user": phrase}])
    for key, quote in labels.items():
        assert records[key] == {"source": "user", "value": plan.query[key], "quote": quote, "turn": 1}


def test_K07_03_area_clauses_keep_both_output_requests():
    plan = parse("给学校做 300 米缓冲，按地块统计，合并重叠区域，导出未覆盖区域图层。", None, True)
    assert plan.action == "buffer" and plan.query["export_uncovered"] and plan.query["radius"] == 300
    other = parse(
        "比较两期影像，第 2 波段，阈值 4，按地块统计共同有效区域的变化面积，地块源 EPSG:4547。",
        None,
        True,
    )
    assert other.action == "change" and other.query == {"band": 2, "threshold": 4, "source": 4547}
