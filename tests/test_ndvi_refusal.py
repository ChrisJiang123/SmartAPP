"""Reject all unsupported NDVI instructions without turning a layer into a distance."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_ndvi import scene

UNSUPPORTED = [
    "不要计算 NDVI",
    "请不要帮我算一下这景影像的 NDVI",
    "帮我算一下这景影像的 NDVI，不用近红外",
    "帮我算一下这两景影像的 NDVI",
    "我想用这幅影像算一下 NDVI 和 NDWI",
    "帮我算一下这景影像的 NDVI，按地块统计平均值",
    "帮我算一下这景影像的 NDVI，红光第1波段，近红外第2波段，再做测绘质检",
    "请帮我用这幅影像算算 NDVI，学校周边 200 米缓冲",
    "帮我算这景影像的NDVI，红光第3波段，近红外第3波段",
    "我想算一下这景影像的NDVI，红光第1波段或第3波段",
    "请不要用红光第 1 波段计算 NDVI",
    "比较两期 NDVI",
    "计算 NDVI，按地块统计",
    "计算 NDVI，再做缓冲区",
    "计算 NDVI，红光第１波段或第２波段",
    "计算 NDVI，红光、红光第2波段",
    "计算 NDVI，红光第2波段、近红外第2波段",
    "计算 NDVI，近红外第0波段",
    "计算 NDVI，红光第33波段",
    "计算 NDVI，红光第1 2波段",
    "计算 NDVI，第 4 波段",
    "计算 NDVI，近红外第 2.5 波段",
]


@pytest.mark.parametrize("words", UNSUPPORTED)
def test_K18_03_K07_03_unsupported_request_never_calculates_or_suggests_a_radius(tmp_path, words):
    path = tmp_path / "错误层号.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, words, [scene(labels=("", ""))])
    response = state["entries"][-1]
    assert not state["current"] and state["pending"]
    assert not response.get("options") and not response.get("pendingBands")
    assert all(v not in response["answer"] for v in ("水源", "距离", "800 米", "500 米"))
    assert any(v in response["answer"] for v in ("波段", "层号", "红光", "植被指数", "NDVI", "空格"))
    reopened = Service(Project(path))
    new = run(reopened, key, "计算 NDVI，红光第2层，近红外第1层")["current"]
    assert new["stats"]["mean"] == 0.125 and new["version"] == 1
    assert new["origins"]["red_band"]["turn"] == new["origins"]["nir_band"]["turn"] == 2


@pytest.mark.parametrize(
    "correction", ["近红外第 2.5 层", "近红外第0层", "近红外第1层或第3层", "近红外第1 2层"]
)
def test_K07_03_RS_F02_retry_retains_only_the_accepted_role(tmp_path, correction):
    app = Service(Project(tmp_path / "补答错误.smartapp"))
    key = app.db.create()
    prompt = run(app, key, "计算 NDVI，红光第2层", [scene(labels=("", ""))])
    entry = prompt["entries"][-1]
    refused = run(app, key, correction)
    row = refused["entries"][-1]
    assert refused["pending"] and not refused["current"]
    assert "距离" not in row["answer"] and "水源" not in row["answer"]
    assert row["pendingBands"] == {"red_band": 2} and row["pendingOrigins"] == entry["pendingOrigins"]
    result = run(app, key, "近红外第1层")["current"]
    assert result["stats"]["mean"] == 0.125
    assert result["origins"]["red_band"]["turn"] == 1 and result["origins"]["nir_band"]["turn"] == 3
