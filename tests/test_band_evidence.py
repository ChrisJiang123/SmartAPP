"""Only the original band, product pair or review phrase can substantiate its own role."""

from copy import deepcopy

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_spec.provenance import verify_origins
from sa_tools.project import Project
from test_lineage import run
from test_ndvi import scene
from test_reviewed_bands import REVIEW


@pytest.mark.parametrize(
    ("field", "wrong"),
    [
        ("red_band", "近红外第2层"),
        ("nir_band", "红光第1层"),
        ("red_band", "第1层"),
        ("red_band", "红光"),
        ("nir_band", "2"),
        ("reviewed_bands", "核对产品说明"),
        ("reviewed_bands", "计算NDVI"),
    ],
)
def test_RS_F02_K07_03_manual_overrides_must_keep_their_role(tmp_path, field, wrong):
    path = tmp_path / "声明.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, REVIEW, [scene()])
    record = state["current"]
    assert record["labelledBands"] == {"red_band": 2, "nir_band": 1}
    assert Service(Project(path)).db.lineage(key, 1)[0]["origins"] == record["origins"]
    incorrect = deepcopy(record["origins"])
    incorrect[field]["quote"] = wrong
    with pytest.raises(Issue, match="integrity"):
        verify_origins(incorrect, record["query"], state["entries"])


@pytest.mark.parametrize("wrong", ["Ｂ０４", "Ｂ０８", "红光", "植被指数"])
def test_RS_F02_K07_03_user_named_pair_only_proves_product_choice(tmp_path, wrong):
    app = Service(Project(tmp_path / "波段标签.smartapp"))
    key = app.db.create()
    pair = "近红外 Ｂ０８ 与 红光 Ｂ０４"
    state = run(app, key, "用" + pair + "计算植被指数", [scene(labels=("B08", "B04"))])
    doc = state["current"]
    records = deepcopy(doc["origins"])
    assert records["named_pair"]["quote"] == pair
    assert records["nir_band"]["source"] == records["red_band"]["source"] == "inferred"
    records["named_pair"]["quote"] = wrong
    with pytest.raises(Issue, match="integrity"):
        verify_origins(records, doc["query"], state["entries"])


@pytest.mark.parametrize(
    ("raw", "replaced"), [("红光2", "红光23"), ("第2层红光", "第12层红光"), ("红光第2层", "红光第２层")]
)
def test_RS_F02_K07_03_distinguish_exact_spelling_and_index(tmp_path, raw, replaced):
    app = Service(Project(tmp_path / "原话.smartapp"))
    key = app.db.create()
    state = run(app, key, raw + "，近红外1", [scene(labels=("", ""))])
    assert state["pending"]
    current = run(app, key, "求NDVI")["current"]
    assert current["origins"]["red_band"]["quote"] == raw
    with pytest.raises(Issue, match="integrity"):
        verify_origins(
            current["origins"], current["query"], [{"user": replaced + "，近红外1"}, {"user": "求NDVI"}]
        )
