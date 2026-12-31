"""A layer index is not an attachment index when a shapefile has sidecars."""

import pytest
from sa_agent.work import Service
from sa_data.parcels import checked_reference
from sa_spec.models import Issue
from sa_tools.project import Project
from test_gis import Q, files
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, parcel
from test_shp import point
from test_zonal_shp import shp


@pytest.mark.parametrize("order", ["shp_first", "dbf_first", "last"])
@pytest.mark.parametrize("question", [NEAR, BUFFER, "水源周围800米缓冲"])
def test_K01_02_K01_05_K07_06_keep_main_file_position_after_grouping(tmp_path, order, question):
    app = Service(Project(tmp_path / "成组水源.smartapp"))
    key = app.db.create()
    group = point(cpg="936")
    plots = files()[1]
    data = {
        "shp_first": [*group, plots],
        "dbf_first": [group[1], plots, *group[2:], group[0]],
        "last": [plots, *group],
    }[order]
    water = {"name": "水源.shp", "position": data.index(group[0]) + 1, "layerPosition": 2}
    first = run(app, key, question, data)["current"]
    assert first["version"] == 1
    reply = parcel(app, key, parcel_id="0", measurement="distance", site_label="水源")
    if question == BUFFER:
        # An unnamed buffer still requires an unqualified distance request.
        assert reply.error == "parcel_site"
        reply = parcel(app, key, parcel_id="0", measurement="distance")
    assert reply.error is None and reply.result["row"]["distance"] == 500
    assert reply.result["referenceFile"] == water and first["referenceFile"] == water
    state = run(app, key, "地块0的距离是多少" if question == BUFFER else "地块0离水源多远")
    assert state["current"] == first and not state["pending"]
    assert f"第 {water['position']} 份文件“水源.shp”" in state["entries"][-1]["answer"]
    item = run(app, key, "地块0的编号从哪来")["entries"][-1]
    origin = item["parcelLookup"]["identifierSource"]
    assert origin["position"] == data.index(plots) + 1 and origin["layerPosition"] == 1
    assert origin["field"] == "id" and "地块.geojson" in item["answer"]


@pytest.mark.parametrize("both", [False, True])
def test_K01_02_K01_05_K07_06_read_dbf_identifier_and_reference(tmp_path, both):
    app = Service(Project(tmp_path / "成组地块.smartapp"))
    key = app.db.create()
    parts = shp()
    data = parts + (point(cpg="936") if both else [files()[0]])
    first = run(app, key, BUFFER, data)["current"]
    assert first["version"] == 1
    reply = parcel(app, key, parcel_id="东区", identifier_source=True)
    assert not reply.error
    origin = reply.result["identifierSource"]
    assert origin == {
        "name": "界线.SHP",
        "position": 1,
        "layerPosition": 1 if both else 2,
        "feature": 2,
        "field": "id",
        "generated": False,
        "trimmed": False,
        "attributes": {"name": "界线.dbf", "position": 2},
    }
    state = run(app, key, "地块东区的编号取自哪列")
    answer = state["entries"][-1]["answer"]
    assert "界线.dbf" in answer and "字段 id" in answer and "第 2 条记录" in answer
    assert "properties." not in answer
    info = parcel(app, key, parcel_id="东区", measurement="distance")
    assert info.result["referenceFile"]["position"] == 6 and state["current"] == first


def test_K01_05_K18_03_check_legacy_layer_order_before_returning_actual_file():
    group = point(cpg="936")
    inputs = [*group, files()[1]]
    old = {"referenceFile": {"position": 2, "name": "水源.shp"}, "query": Q}
    current = old["referenceFile"] | {"position": 1, "layerPosition": 2}
    assert checked_reference(inputs, old) == (current, {"水源"})
    for item in [
        old["referenceFile"] | {"position": 1},
        current | {"position": True},
        current | {"position": 2},
        current | {"layerPosition": 1},
    ]:
        with pytest.raises(Issue, match="integrity"):
            checked_reference(inputs, old | {"referenceFile": item})
    with pytest.raises(Issue):
        checked_reference(inputs[1:], old)
