"""Use the archived role-specific questions on synthetic scenes with no band labels."""

import numpy as np
import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_lineage import run
from test_ndvi_example import four_layers

PROMPTS = (
    ("计算单景 NDVI。", {}),
    ("NDVI", {}),
    ("帮我算一下这景影像的 NDVI", {}),
    ("请帮我用这幅卫星影像算算归一化植被指数。", {}),
    ("我想计算一下单景影像的 NDVI，红光第１波段", {"red_band": 1}),
    ("麻烦你帮我用第２波段近红外算这张遥感影像的NDVI", {"nir_band": 2}),
    ("请用红光与近红外计算归一化植被指数", {}),
    ("计算 NDVI，红光第 1 波段", {"red_band": 1}),
    ("用第８波段的近红外求单景 NDVI", {"nir_band": 8}),
    ("计算NDVI，近红外、红光波段为３２", {"red_band": 32}),
    ("请计算单景NDVI，近红外第２波段，红光", {"nir_band": 2}),
)


def plain_scene():
    layers = np.arange(1, 33, dtype=np.float32)[:, None, None] * np.ones((32, 2, 2), dtype=np.float32)
    return four_layers(layers, labels=False)


@pytest.mark.parametrize("text,known", PROMPTS)
def test_K18_03_RS_F02_K07_03_ask_only_for_unresolved_roles(tmp_path, text, known):
    path = tmp_path / "波段续问.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    plan = parse(text, None, True)
    assert plan.action == "ndvi" and plan.query == known
    asked = run(app, key, text, [plain_scene()])
    assert asked["pending"] and not asked["current"]
    entry = asked["entries"][-1]
    assert entry["needNdvi"] and entry["pendingBands"] == known
    assert set(entry["pendingOrigins"]) == set(known)
    parts = []
    if "red_band" not in known:
        parts.append("红光第1层")
        assert "红光" in entry["answer"]
    if "nir_band" not in known:
        parts.append("近红外第2层")
        assert "近红外" in entry["answer"]
    reopened = Service(Project(path))
    completed = run(reopened, key, "、".join(parts))["current"]
    red, nir = known.get("red_band", 1), known.get("nir_band", 2)
    assert completed["query"]["red_band"] == red and completed["query"]["nir_band"] == nir
    assert completed["stats"]["mean"] == pytest.approx((nir - red) / (nir + red))
    for role in ("red_band", "nir_band"):
        source = completed["origins"][role]
        assert source["turn"] == (1 if role in known else 2) and source["source"] == "user"


@pytest.mark.parametrize(
    "text",
    [
        "计算NDVI，红光、红光波段为32",
        "请用近红外和近红外计算NDVI",
        "不要用第8波段的近红外求单景NDVI",
        "计算单景NDVI，近红外第2波段，红光，统计全县",
        "计算单景NDVI，近红外第2波段，红光第0波段",
        "请用红光与近红外计算归一化植被指数，再计算NDWI",
    ],
)
def test_K18_03_RS_F02_unrecognised_clause_does_not_become_a_missing_band(text):
    with pytest.raises(Issue):
        parse(text, None, True)
