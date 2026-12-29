"""A named pair specifies a product, not positions, in both archived word orders."""

from copy import deepcopy

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_spec.provenance import verify_origins
from sa_tools.project import Project
from test_lineage import run
from test_ndvi import scene

NAMES = (
    ("请帮我用 B08 和 B04 计算这景影像的 NDVI。", "B08 和 B04"),
    ("计算单景 NDVI，red B04、nir B08", "red B04、nir B08"),
    ("请用 NIR Ｂ０８ 与 RED Ｂ０４ 计算植被指数", "NIR Ｂ０８ 与 RED Ｂ０４"),
)


@pytest.mark.parametrize("message,quote", NAMES)
@pytest.mark.parametrize("labels", [("", ""), ("NIR", "Red"), ("B08", "B04"), ("B04", "B08")])
def test_K18_03_RS_F02_K07_03_product_words_need_label_evidence_or_a_reply(
    tmp_path, message, quote, labels
):
    path = tmp_path / "波段编号.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, message, [scene(labels=labels)])
    explicit = "B04" not in labels
    if explicit:
        assert not state["current"] and state["pending"]
        first = state["entries"][-1]
        assert first["needNdvi"] and set(first["pendingOrigins"]) == {"named_pair"}
        state = run(Service(Project(path)), key, "红光第2层、近红外第1层")
    value = state["current"]
    assert value and value["version"] == 1 and value["analysis"] == "ndvi"
    assert value["query"]["red_band"] == (2 if explicit else labels.index("B04") + 1)
    assert value["query"]["nir_band"] == 3 - value["query"]["red_band"]
    evidence = deepcopy(value["origins"])
    assert evidence["named_pair"] == {"value": True, "source": "user", "quote": quote, "turn": 1}
    assert evidence["nir_band"]["source"] == ("user" if explicit else "inferred")
    assert Service(Project(path)).db.lineage(key, 1)[0]["origins"] == evidence
    evidence["named_pair"]["quote"] = quote.split(" ")[0]
    with pytest.raises(Issue, match="integrity"):
        verify_origins(evidence, value["query"], state["entries"])


@pytest.mark.parametrize(
    "pair",
    [
        "red B08、nir B04",
        "red B04、red B04",
        "red B04、近红外第8层",
        "infrared B04、nir B08",
        "red B04、nir B08，仅北边",
    ],
)
def test_K18_03_RS_F02_conflicting_codes_do_not_override_metadata(tmp_path, pair):
    app = Service(Project(tmp_path / "冲突.smartapp"))
    state = run(app, app.db.create(), "计算单景 NDVI，" + pair, [scene(labels=("B08", "B04"))])
    assert not state["current"] and not state["entries"][-1].get("needNdvi")
