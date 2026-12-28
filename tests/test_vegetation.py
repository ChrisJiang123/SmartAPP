"""Context, role order and explicit layer references in single-scene requests."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_ndvi import scene
from test_service import ready


@pytest.mark.parametrize(
    "text",
    [
        "请算一下这张卫星影像的归一化植被指数，近红外第１层、红光第２层",
        "求 NDVI，第２波段是红光，第１波段为近红外",
        "用近红外第1波段和红光第2波段计算单景 NDVI",
        "红光第2波段与近红外第1波段，计算归一化差值植被指数",
        "我想计算 NDVI，红光波段：2，近红外波段：1。",
    ],
)
def test_K07_03_explicit_pair(text):
    plan = parse(text, None, True)
    assert plan.action == "ndvi" and plan.query == {"red_band": 2, "nir_band": 1}


@pytest.mark.parametrize(
    "text",
    [
        "不要算 NDVI，红光第2层，近红外第1层",
        "计算 NDVI，红光2，红光1",
        "求 NDVI，红光第3层，近红外第3层",
        "计算 NDVI，红光0，近红外1",
        "计算 NDVI，红光2，近红外1，按地块统计",
        "计算 NDVI，红光2，近红外1，导出到D盘",
    ],
)
def test_K07_03_unrecognized_remainders(text):
    with pytest.raises(Issue):
        parse(text, None, True)


@pytest.mark.parametrize("first,last", [("红光第2层", "近红外第1层"), ("近红外第1层", "红光第2层")])
def test_K07_03_one_missing_reopen_and_recover(tmp_path, first, last):
    path = tmp_path / "影像.smartapp"
    service = Service(Project(path))
    key = service.db.create()
    service.submit(key, "计算NDVI，" + first, [scene(labels=("", ""))])
    waiting = ready(service, key)
    assert waiting["pending"] and last.split("第")[0] in waiting["entries"][-1]["answer"]
    service = Service(Project(path))
    service.submit(key, last.split("第")[0] + "第9层", [])
    retry = ready(service, key)
    assert not retry["current"] and retry["pending"]
    service.submit(key, last, [])
    out = ready(service, key)["current"]
    assert out["version"] == 1 and out["stats"]["mean"] == pytest.approx(0.125)


def test_K07_03_codes_are_not_layer_numbers():
    plan = parse("用 B04 和 B08 计算 NDVI", None, True)
    assert plan.action == "ndvi" and plan.query == {"named_pair": True}
    result = execute("rs.ndvi", plan.query, [scene(labels=("B08", "B04"))])
    assert result.result["query"]["red_band"] == 2 and result.result["query"]["nir_band"] == 1
    assert result.result["query"]["named_pair"]
    assert execute("rs.ndvi", {"red_band": 1}, [scene()]).error == "band_disagreement"
    assert execute("rs.ndvi", {"red_band": 3}, [scene()]).error == "band_range"
