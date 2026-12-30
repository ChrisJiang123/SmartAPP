"""A named parcel projection must survive both the comparison and the source audit."""

from copy import deepcopy

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_spec.provenance import verify_origins
from sa_tools.project import Project
from test_lineage import run
from test_zonal_preflight_chat import batch
from test_zonal_projection import REQUEST

REFERENCE = "ＥＰＳＧ： ４５４７"


@pytest.mark.parametrize(
    "label",
    [
        "地块的源坐标系为",
        "宗地坐标系是",
        "地块的原始坐标系：",
        "宗地源投影为",
        "地块坐标系",
    ],
)
def test_K07_03_K18_03_recognize_parcel_projection_at_each_stage(label):
    clause = label + " " + REFERENCE
    complete = parse(REQUEST + "，" + clause, None, True)
    assert complete.action == "change"
    assert complete.query == {"band": 1, "threshold": 5, "source": 4547}
    for removed in ("，阈值５", "，第１波段", "，第１波段，阈值５"):
        partial = parse(REQUEST.replace(removed, "") + "，" + clause, None, True)
        assert partial.action == "ask_change" and partial.query["source"] == 4547
    check = parse("核对两期影像，第1层，" + clause, None, True)
    assert check.action == "inspect_pair" and check.query == {"band": 1, "source": 4547}


@pytest.mark.parametrize(
    "clause",
    [
        "地块的目标坐标系为 EPSG:4547",
        "地块的计算投影为 EPSG:4547",
        "影像的源坐标系为 EPSG:4547",
        "地块的源坐标系不是 EPSG:4547",
        "地块的源坐标系为 EPSG:45第1波段47",
        "宗地坐标系为 EPSG:4547 或 4546",
        "宗地坐标系为 EPSG:4547，地块源EPSG:4547",
        "地块的原始坐标系为 EPSG:4547.1",
        "地块的源坐标系为 EPSG:4547，按村汇总",
    ],
)
def test_K07_03_never_acknowledge_an_unrelated_projection(clause):
    with pytest.raises(Issue):
        parse(REQUEST + "，" + clause, None, True)


@pytest.mark.parametrize("prefix", ["地块的源坐标系为", "宗地坐标系是"])
def test_K07_03_K18_03_record_original_code_only_from_the_declared_parcels(tmp_path, prefix):
    path = tmp_path / "地块记录.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    first = run(app, key, REQUEST + "，" + prefix + REFERENCE, batch())
    current = first["current"]
    assert current and current["zonal"]["changed"] == 2
    proof = current["origins"]["source"]
    assert proof == {"turn": 1, "source": "user", "quote": REFERENCE, "value": 4547}
    altered = deepcopy(first["entries"])
    altered[0]["user"] = REQUEST + "，影像的源坐标系为" + REFERENCE
    with pytest.raises(Issue, match="integrity"):
        verify_origins(current["origins"], current["query"], altered)
    revised = run(Service(Project(path)), key, "阈值改为4")["current"]
    assert revised["version"] == 2 and revised["origins"]["source"] == proof


def test_K07_03_K18_03_preflight_cannot_turn_into_a_comparison(tmp_path):
    path = tmp_path / "预检记录.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    assert run(app, key, "核对两期影像，第1层", batch())["pending"]
    info = run(Service(Project(path)), key, "宗地的源坐标系为 " + REFERENCE)
    assert not info["current"] and "未读取像元" in info["entries"][-1]["answer"]
    current = run(Service(Project(path)), key, "阈值5")["current"]
    assert current["zonal"]["changed"] == 2
    assert current["origins"]["source"]["turn"] == 2
    assert current["origins"]["source"]["quote"] == REFERENCE
