"""Follow a known synthetic point set across the projection paths without publishing it."""

import hashlib
import json

import pytest
from sa_agent.work import Service
from sa_data import sample
from sa_tools.project import Project
from sa_tools.registry import execute
from test_csv_points import table
from test_custom_projection import Q as CUSTOM
from test_gis import layer
from test_lineage import run


@pytest.fixture
def documents(monkeypatch):
    rows = [[500000, 3300000], [500100, 3300100]]
    reference = [[str(i), float(e), float(n)] for i, (e, n) in enumerate(rows)]
    raw = json.dumps(reference, separators=(",", ":")).encode()
    monkeypatch.setattr(sample, "SITE_DIGEST", hashlib.sha256(raw).hexdigest())
    return [
        layer("基准点", "Point", rows),
        table("点号,E,N,EPSG\n1,500100,3300100,4547\n0,500000,3300000,4547\n"),
    ]


@pytest.mark.parametrize(
    ("name", "params"),
    [
        ("crs.recommend", {}),
        ("crs.suggest", {}),
        ("crs.geographic", {"title": "经纬度"}),
        ("crs.project", {"meridian": 114, "prefix": True, "title": "带号"}),
        ("crs.custom", CUSTOM),
    ],
)
def test_K18_03_K02_01_synthetic_points_remain_identifiable(documents, name, params):
    for doc in documents:
        before = doc.model_dump()
        answer = execute(name, params, [doc])
        assert not answer.error, answer
        assert answer.result["demo"] and answer.result["siteExample"]
        assert sum("示例" in word for word in answer.notices) == 1
        assert doc.model_dump() == before
    different = documents[0].model_copy(deep=True)
    different.content = different.content.replace("500100", "500101")
    ordinary = execute(name, params, [different])
    assert not ordinary.error
    assert not ordinary.result.get("demo") and not ordinary.result.get("siteExample")


def test_K18_03_K01_05_projection_versions_keep_demo(documents, tmp_path):
    project = Project(tmp_path / "试算.smartapp")
    key = project.create()
    state = run(Service(project), key, "转成 2000 三度带 114 度，加带号", [documents[0]])
    result = state["current"]
    assert result["siteExample"] and result["demo"]
    assert "示例" in state["entries"][-1]["answer"]
    edited = run(Service(project), key, "把标题改成检查点")
    assert edited["current"]["demo"] and edited["current"]["siteExample"]
    assert all(v["demo"] for v in project.lineage(key, 2))
