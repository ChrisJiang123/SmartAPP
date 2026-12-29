"""Archived parcel sources must already be metric before a zonal comparison."""

import json

import pytest
from pyproj import Transformer
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import Q, pair
from test_lineage import run
from test_zonal import parcels

REQUEST = "对比两期遥感影像，第１波段，阈值５，按地块统计变化面积"


@pytest.mark.parametrize("code", [4490, 4326])
@pytest.mark.parametrize(
    "request_text", [REQUEST, REQUEST.replace("，阈值５", ""), REQUEST.replace("，第１波段", ""), ""]
)
def test_K18_03_K07_03_no_geographic_zones(request_text, code):
    text = (request_text + "，" if request_text else "") + f"地块源 EPSG:{code}"
    prior = None if request_text else {"zonalPending": Q}
    with pytest.raises(Issue, match="zonal_projection"):
        parse(text, prior, bool(request_text))


def test_K18_03_K02_02_check_declared_source_before_reprojection():
    polygon = parcels([(0, -20, 40, 0)])
    obj = json.loads(polygon.content)
    ring = obj["features"][0]["geometry"]["coordinates"][0]
    to_ll = Transformer.from_crs(4547, 4490, always_xy=True)
    ring[:] = [to_ll.transform(e, n) for e, n in ring]
    obj["crs"]["properties"]["name"] = "EPSG:4490"
    polygon.content = json.dumps(obj)
    old = polygon.content
    answer = execute("rs.zonal", Q | {"source": 4490}, [*pair(), polygon])
    assert answer.error == "zonal_projection" and not answer.result
    assert polygon.content == old
    assert execute("rs.zonal", Q | {"source": 4547}, [*pair(), polygon]).error == "source_conflict"


def test_K18_03_K07_03_recover_projection_after_reopen(tmp_path):
    path = tmp_path / "分区.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    data = [*pair(), parcels([(0, -20, 40, 0)])]
    pending = run(app, key, REQUEST, data)
    assert pending["pending"]
    for code in [4490, 4326]:
        app = Service(Project(path))
        state = run(app, key, f"地块源EPSG:{code}", [])
        assert state["pending"] == pending["pending"] and not state["current"]
        assert "米制投影" in state["entries"][-1]["answer"]
    result = run(Service(Project(path)), key, "地块源 EPSG:4547", [])["current"]
    assert result["version"] == 1 and result["zonal"]["changed"] == 2
    assert result["origins"]["source"]["turn"] == 4
    assert result["origins"]["threshold"]["turn"] == 1
