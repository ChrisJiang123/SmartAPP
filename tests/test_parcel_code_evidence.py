"""A zonal comparison can cite only the parcel source, even when the threshold equals it."""

from copy import deepcopy

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_spec.provenance import verify_origins
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_zonal import parcels
from test_zonal_projection import REQUEST

SCOPE = REQUEST.replace("阈值５", "阈值4547")


def inputs():
    return [*pair(), parcels([(0, -20, 40, 0)])]


@pytest.mark.parametrize("quote", ["阈值4547", "4547", "地块源", "EPSG", "第１波段"])
def test_K07_03_K18_03_only_the_declared_reference_can_verify_a_zone(tmp_path, quote):
    app = Service(Project(tmp_path / "地块投影.smartapp"))
    state = run(app, app.db.create(), SCOPE + "，地块源 EPSG:4547", inputs())
    current = state["current"]
    records = deepcopy(current["origins"])
    assert records["source"]["quote"] == "EPSG:4547"
    records["source"]["quote"] = quote
    with pytest.raises(Issue, match="integrity"):
        verify_origins(records, current["query"], state["entries"])


@pytest.mark.parametrize(
    "changed",
    ["EPSG:4547", "影像源EPSG:4547", "地块源EPSG:45470", "宗地源EPSG:4547.01", "地块源EPSG:4547米"],
)
def test_K07_03_K18_03_reject_a_different_role_or_code(tmp_path, changed):
    app = Service(Project(tmp_path / "角色.smartapp"))
    doc = run(app, app.db.create(), SCOPE + "，地块源EPSG:4547", inputs())["current"]
    with pytest.raises(Issue, match="integrity"):
        verify_origins(doc["origins"], doc["query"], [{"user": SCOPE + "，" + changed}])


@pytest.mark.parametrize(
    ("reply", "fragment"),
    [("ＥＰＳＧ：４５４７。", "ＥＰＳＧ：４５４７"), ("宗地源投影 EPSG 4547", "EPSG 4547")],
)
def test_K07_03_K18_03_later_answer_survives_threshold_change(tmp_path, reply, fragment):
    path = tmp_path / "补地块源.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    assert run(app, key, SCOPE, inputs())["pending"]
    first = run(app, key, reply)["current"]
    proof = first["origins"]["source"]
    assert proof == {"turn": 2, "source": "user", "quote": fragment, "value": 4547}
    reopened = Service(Project(path))
    second = run(reopened, key, "阈值改为5")["current"]
    assert second["version"] == 2 and second["origins"]["source"] == proof
    assert second["zonal"]["changed"] == 2
    assert len(reopened.db.lineage(key, 2)) == 2
