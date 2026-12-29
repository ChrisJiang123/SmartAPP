"""A height datum's year cannot document the common survey projection."""

from copy import deepcopy

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_spec.provenance import verify_origins
from sa_tools.project import Project
from test_lineage import run
from test_survey import sample
from test_survey_code_boundaries import DATUM, GOAL


@pytest.mark.parametrize("bad", ["1985", DATUM, "4547", "EPSG", "检查点"])
def test_K07_03_K18_03_plane_code_must_match_original_fragment(tmp_path, bad):
    path = tmp_path / "测量依据.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    text = GOAL + "共同投影 EPSG 4547 " + DATUM
    state = run(app, key, text, [sample()])
    current = state["current"]
    records = deepcopy(current["origins"])
    assert records["epsg"]["quote"] == "EPSG 4547"
    assert Service(Project(path)).db.lineage(key, 1)[0]["origins"] == records
    records["epsg"]["quote"] = bad
    with pytest.raises(Issue, match="integrity"):
        verify_origins(records, current["query"], state["entries"])


@pytest.mark.parametrize("suffix", ["8", ".0", "米"])
def test_K07_03_code_prefix_does_not_verify_a_longer_number(tmp_path, suffix):
    app = Service(Project(tmp_path / "编号.smartapp"))
    state = run(app, app.db.create(), GOAL + "EPSG:4547，" + DATUM, [sample()])
    doc = state["current"]
    with pytest.raises(Issue, match="integrity"):
        verify_origins(
            doc["origins"], doc["query"], [{"user": GOAL + "EPSG:4547" + suffix + "，" + DATUM}]
        )


@pytest.mark.parametrize("reply", ["４５４７", "ＥＰＳＧ：４５４７", "EPSG 4547"])
def test_K01_04_K07_03_bare_number_only_in_an_answer(tmp_path, reply):
    path = tmp_path / "补答.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    assert run(app, k, GOAL + "投影待核实，" + DATUM, [sample()])["pending"]
    doc = run(Service(Project(path)), k, reply)["current"]
    record = doc["origins"]["epsg"]
    assert record["turn"] == 2 and record["quote"] == reply
    assert app.db.lineage(k, 1)[0]["origins"]["epsg"] == record
    changed = deepcopy(doc["origins"])
    changed["epsg"]["quote"] = "EPSG:4546"
    with pytest.raises(Issue, match="integrity"):
        verify_origins(changed, doc["query"], [{"user": GOAL + DATUM}, {"user": "EPSG:4546"}])


def test_K07_03_projection_followed_by_rmse(tmp_path):
    app = Service(Project(tmp_path / "误差.smartapp"))
    state = run(app, app.db.create(), "检查点误差，EPSG:4547 RMSE，" + DATUM, [sample()])
    assert state["current"]["origins"]["epsg"]["quote"] == "EPSG:4547"
