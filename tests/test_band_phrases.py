"""Role-first and number-first wording must resolve to the same original band quotes."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_lineage import run
from test_ndvi import scene


@pytest.mark.parametrize(
    "words,red,nir",
    [
        ("帮我算一下这景影像的 NDVI，红光第 3 波段，近红外第 4 波段。", 3, 4),
        ("请帮我用这幅卫星影像算算归一化植被指数，近红外波段为４、红光波段为３。", 3, 4),
        ("我想用第 3 波段红光和第 4 波段近红外计算一下这张影像的 NDVI", 3, 4),
        ("请计算归一化植被指数，近红外波段为８、红光波段为４。", 4, 8),
        ("用单景遥感影像，第４波段的红光和第８波段的近红外计算 ndvi", 4, 8),
        ("计算单景 NDVI，红光第4波段，近红外第8波段", 4, 8),
    ],
)
def test_K18_02_RS_F02_archived_single_scene(words, red, nir):
    result = parse(words, None, True)
    assert result.action == "ndvi" and result.query == {"red_band": red, "nir_band": nir}


TASKS = [
    (
        "请帮我用这幅卫星影像算算归一化植被指数，近红外波段为１、红光波段为２。",
        "红光波段为２",
        "近红外波段为１",
    ),
    ("我想用第 2 波段红光和第 1 波段近红外计算一下这张影像的 NDVI", "第 2 波段红光", "第 1 波段近红外"),
    ("用单景遥感影像，第２波段的红光和第１波段的近红外计算 ndvi", "第２波段的红光", "第１波段的近红外"),
]


@pytest.mark.parametrize("words,red,nir", TASKS)
def test_K07_03_K18_03_text_to_grid_and_origin(tmp_path, words, red, nir):
    app = Service(Project(tmp_path / "双波段.smartapp"))
    key = app.db.create()
    current = run(app, key, words, [scene(labels=("", ""))])["current"]
    assert current["count"] == 4 and current["stats"]["mean"] == 0.125
    for role, quote in (("red_band", red), ("nir_band", nir)):
        origin = current["origins"][role]
        assert origin["source"] == "user" and origin["quote"] == quote
    assert app.db.lineage(key, 1)[-1]["origins"] == current["origins"]


@pytest.mark.parametrize(
    "words",
    [
        "请不要用第2波段红光和第1波段近红外计算植被指数",
        "用两期影像，第2波段红光和第1波段近红外计算植被指数",
        "第2波段红光和第1波段红光计算植被指数",
        "第2波段红光和第2波段近红外计算植被指数",
        "我想用第3波段红光和第4波段近红外计算一下这张影像的NDVI再做缓冲区",
        "第1 2波段红光和第1波段近红外计算植被指数",
        "第2波段的红光和第1波段的近红外计算NDVI，按地块统计",
        "计算一下这张影像的NDVI，红光第 2 波段或第 1 波段",
        "把第 2 波段红光和第 1 波段近红外改成第3波段",
    ],
)
def test_K07_03_K18_02_reject_negation_and_extra_steps(words):
    with pytest.raises(Issue):
        parse(words, None, True)


def test_K18_03_never_take_layer_33_from_two_band_scene(tmp_path):
    app = Service(Project(tmp_path / "双波段.smartapp"))
    for task in ["计算 NDVI，红光第33波段", "计算 NDVI，近红外第33波段，红光第4波段"]:
        assert not run(app, app.db.create(), task, [scene()])["current"]
