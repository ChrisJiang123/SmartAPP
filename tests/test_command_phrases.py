"""Three complete user utterances for each migrated conversational operation."""

import pytest
from sa_agent import work
from sa_tools.project import Project
from sa_tools.registry import COMMANDS, execute
from test_buffer_guide import layers
from test_change import pair
from test_custom_projection import REQUEST
from test_geographic import projected
from test_geopackage import package
from test_gis import files
from test_helmert import sample as spatial
from test_lineage import run
from test_ndvi import scene
from test_projection import points
from test_survey import sample
from test_utm import points as wgs
from test_zonal import example

# Independent synthetic inputs reused by CLI and desktop tests.
UTTERANCES = {
    "gis.near": (
        files,
        ["查水源800米以内的地块", "找出距离水源八百米以内的田块", "水源周边0.8公里的地块"],
    ),
    "gis.buffer": (files, ["水源周边800米缓冲区", "统计水源八百米覆盖面积", "查水源0.8公里缓冲"]),
    "gis.buffer_projection": (
        layers,
        [
            "学校周边100米缓冲，源 EPSG:4490",
            "学校附近100米缓冲区，源EPSG:4490",
            "学校周边0.1公里，统计覆盖面积，源EPSG:4490",
        ],
    ),
    "survey.fit": (
        lambda: [sample()],
        [
            "求四参数，EPSG:4547，椭球高",
            "检查点残差，椭球高，EPSG:4547",
            "按EPSG:4547和椭球高拟合平面四参数",
        ],
    ),
    "survey.helmert": (
        lambda: [spatial()],
        [
            "拟合布尔沙七参数，源EPSG:4547，参考EPSG:32650，椭球高，位置矢量法",
            "计算三维七参数，源坐标系EPSG:4547，目标投影EPSG:32650，大地高，位置向量法",
            "按位置矢量法解算公共点七参数，源EPSG:4547，目标EPSG:32650，均为椭球高",
        ],
    ),
    "crs.project": (
        points,
        ["请将点表投影至EPSG：4547", "国家2000三度带第38带", "CGCS2000三度分带，中央子午线114°"],
    ),
    "crs.geographic": (projected, ["还原为经纬度", "转成EPSG:4490", "帮我把这批点表反算为经纬度"]),
    "crs.web": (wgs, ["转到伪墨卡托 EPSG:3857", "投影到网页墨卡托", "转成 Web 墨卡托投影"]),
    "crs.utm": (wgs, ["转成 WGS84 UTM 50N", "投影到UTM 50北半球", "目标坐标系为EPSG:32650"]),
    "crs.recommend": (points, ["推荐一下坐标系", "请推荐合适的投影", "这份点表应该用哪种坐标系"]),
    "crs.suggest": (
        points,
        ["转成2000三度带", "请将这批点位换成3度分带", "帮我投影至CGCS2000三度带坐标"],
    ),
    "crs.utm_suggest": (wgs, ["转为WGS84 UTM", "请把这批坐标换成UTM投影", "投影至UTM坐标"]),
    "crs.custom": (
        points,
        [
            REQUEST,
            "用2000自定义三度带，东加常数为700000米，北加常数为-1200米，中央子午线114.25度",
            "投影到国家2000自定义3度分带，北加常数-1200m、东加常数700000m、中央经线114.25°",
        ],
    ),
    "rs.zonal": (
        example,
        [
            "比较两期影像，第1层，阈值5，按地块统计变化面积，地块源 EPSG:4547",
            "双时相变化，波段1，阈值取5，按宗地汇总变化像元，宗地源坐标系EPSG:4547",
            "地块源投影EPSG:4547，按地块汇总两期影像变化，第1波段，绝对差阈值是5",
        ],
    ),
    "rs.change": (
        pair,
        [
            "比较两期影像，第1波段，阈值5",
            "双时相变化检测，波段1，阈值取5",
            "前后两期栅格差值，第1层，阈值设为5",
        ],
    ),
    "rs.check_pair": (
        pair,
        ["核对两期影像第1波段", "双时相栅格第1层可以做差吗", "检查一下前后两期影像，波段1"],
    ),
    "rs.ndvi": (
        lambda: [scene()],
        [
            "归一化植被指数，近红外第1层、红光第2层",
            "求NDVI，第2波段是红光，第1波段为近红外",
            "用近红外第1波段和红光第2波段计算单景NDVI",
        ],
    ),
    "rs.bands": (
        lambda: [scene()],
        ["查看影像波段", "识别红光和近红外", "请检查一下这张影像的波段层号"],
    ),
    "data.check": (files, ["预检", "数据体检", "看看数据有没有问题"]),
    "data.parcel_check": (lambda: files()[1:], ["检查地块", "核对这些地块的编号", "这批地块是否重叠"]),
    "data.gpkg_catalog": (
        lambda: [package()],
        ["查看GeoPackage图层", "请列出GPKG图层目录", "帮我核对GeoPackage的图层"],
    ),
}

# Read-only operations with an existing version as a prerequisite.
HISTORY = {
    "project.parcels": ("gis.near", ["定位地块0", "第1版的地块0在哪里", "地块编号0入选了吗"]),
    "project.points": ("crs.project", ["这张图有几个测点", "第1版有几个测点", "测点数量是多少"]),
    "survey.archive": ("survey.fit", ["导出检查点成果包", "下载第1版的测绘检查包", "把四参数结果打包"]),
    "rs.ndvi_archive": ("rs.ndvi", ["打包植被指数", "下载第1版的NDVI统计包", "帮我导出植被指数成果包"]),
    "gis.buffer_archive": (
        "gis.buffer",
        ["打包缓冲区结果", "下载第1版的地块覆盖包", "导出缓冲区成果包"],
    ),
    "project.audit": ("crs.project", ["核对本次对话", "检查一下此次对话数据", "验证对话的完整性"]),
    "project.lineage": ("gis.near", ["追溯当前版本", "查看第1版的来源", "这张图是怎么来的"]),
}

# Archive requests exercise both registered handlers in test_summary_dialogue.
ATTACHMENTS = {"data.summary", "data.unpack"}
SYSTEM = {"project.clear", "project.expire", "project.records"}


def test_K18_02_route_inventory():
    assert set(UTTERANCES) | set(HISTORY) | ATTACHMENTS | SYSTEM == set(COMMANDS)
    for _, words in [*UTTERANCES.values(), *HISTORY.values()]:
        assert len(set(words)) >= 3


@pytest.mark.parametrize("name", [*UTTERANCES, *HISTORY])
@pytest.mark.parametrize("index", range(3))
def test_K18_02_single_utterance(tmp_path, monkeypatch, name, index):
    app = work.Service(Project(tmp_path / "语句.smartapp"))
    k = app.db.create()
    before = None
    if name in HISTORY:
        required, words = HISTORY[name]
        source, prior = UTTERANCES[required]
        before = run(app, k, prior[0], source())["current"]
        assert before
        inputs = []
    else:
        source, words = UTTERANCES[name]
        inputs = source()
    calls = []

    def observe(route, *args, **kwargs):
        response = execute(route, *args, **kwargs)
        calls.append((route, response.outcome, response.error))
        return response

    monkeypatch.setattr(work, "execute", observe)
    state = run(app, k, words[index], inputs)
    entry = state["entries"][-1]
    assert entry["answer"] and not entry.get("retry")
    changed = COMMANDS[name].modifies
    assert calls == [(name, "changed" if changed else "unchanged", None)], (
        words[index],
        entry["answer"],
        calls,
    )
    if changed:
        assert state["current"]["version"] == 1 and not state["pending"]
        assert app.db.lineage(k, 1)[0]["command"] == name
    else:
        assert state["current"] == before


@pytest.mark.parametrize("words", ["转到EPSG:3857", "EPSG:4326"])
def test_K18_02_code_alone_does_not_assume_web_map(tmp_path, words):
    app = work.Service(Project(tmp_path / "坐标.smartapp"))
    state = run(app, app.db.create(), words, wgs())
    assert not state["current"]
    assert "Web 墨卡托" in state["entries"][-1]["answer"]
