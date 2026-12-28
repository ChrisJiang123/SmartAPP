"""The geometry file and its matched Chinese attribute table are one input layer."""

import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_change import Q as CHANGE
from test_change import pair
from test_gis import Q, files
from test_lineage import run
from test_shp import point
from test_zonal_shp import shp


@pytest.mark.parametrize("label,origin", [("GB18030", "cpg"), (None, "detected")])
def test_K01_05_K18_03_shape_read_details_group_no_values(label, origin):
    f = point("gb18030", "测区𠀀地块", label)
    info = execute("gis.near", Q, [*f, files()[1]]).result["shapeReadings"][0]
    assert info["epsg"] == 4547 and info["count"] == 1
    assert info["encoding"] == "gb18030" and info["origin"] == origin
    assert info["parts"] == sorted(p.name for p in f)
    assert info["name"] == "水源.shp" and "测区" not in str(info)
    changed = execute("rs.zonal", CHANGE, [*pair(), *shp()])
    assert changed.result["shapeReadings"][0]["count"] == 2
    assert changed.result["shapeReadings"][0]["name"] == "界线.SHP"


def test_K01_05_choice_cached_metadata_rechecked_and_no_secret_values(tmp_path):
    root = tmp_path / "核对.smartapp"
    svc = Service(Project(root))
    k = svc.db.create()
    run(svc, k, "500米", point() + [files()[1]])
    first = run(svc, k, "GBK")["current"]
    assert first["shapeReadings"][0]["origin"] == "user"
    svc = Service(Project(root))
    second = run(svc, k, "改成800米")["current"]
    assert first["shapeReadings"] == second["shapeReadings"]
    history = run(svc, k, "查看来源")["entries"][-1]["lineage"]
    assert all(sum("shapeReading" in f for f in row["sources"]) == 1 for row in history)
    assert history[0]["sources"][0]["shapeReading"] == first["shapeReadings"][0]
    with sqlite3.connect(svc.db.path) as db:
        db.execute(
            "UPDATE versions SET result=json_set(result,'$.shapeReadings[0].encoding','wrong') WHERE num=1"
        )
    with pytest.raises(Issue, match="integrity"):
        svc.db.lineage(k, 2)
    assert execute("project.audit", {}, [], workspace=ProjectRef(svc.db.path, k)).error == "integrity"
