"""A documented central scale is used only when supplied. Never infer it from a height."""

import json

import pytest
from pyproj import CRS, Transformer
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_custom_projection import REQUEST, Q
from test_lineage import run
from test_projection import points


@pytest.mark.parametrize("scale", [0.9996, 1.0, 1.000025, 1.0001])
def test_K02_01_K02_03_explicit_central_scale(scale):
    reply = execute("crs.custom", Q | {"scale_factor": scale}, points())
    result = reply.result
    assert not reply.error and result["crs"] is None and result["roundtripMm"] <= 0.1
    assert str(scale) in reply.notices[0]
    target = CRS.from_wkt(result["customWkt"])
    parameters = {p.code: p.value for p in target.coordinate_operation.params}
    assert parameters["8805"] == scale
    reference = Transformer.from_pipeline(
        f"+proj=tmerc +ellps=GRS80 +lon_0=114.25 +k_0={scale} +x_0=700000 +y_0=-1200"
    )
    direct = execute("crs.custom", Q, points()).result
    original = json.loads(points()[0].content)["features"]
    for row, prior, ll in zip(result["rows"], direct["rows"], original, strict=True):
        e, n = reference.transform(*ll["geometry"]["coordinates"])
        assert abs(e - row["east"]) < 0.0001 and abs(n - row["north"]) < 0.0001
        assert abs((prior["east"] - 700000) * scale + 700000 - e) < 0.0001
        assert abs((prior["north"] + 1200) * scale - 1200 - n) < 0.0001


def test_K02_01_K07_03_scale_evidence_and_undo(tmp_path):
    app = Service(Project(tmp_path / "独立坐标.smartapp"))
    key = app.db.create()
    original = run(app, key, REQUEST, points())["current"]
    assert "scale_factor" not in original["query"]
    updated = run(app, key, "中央经线比例因子改为1.000025")["current"]
    assert updated["origins"]["scale_factor"]["turn"] == 2
    assert updated["origins"]["central"]["turn"] == 1
    assert updated["rows"] != original["rows"]
    changed = run(app, key, "东加常数改为710000米")["current"]
    assert changed["query"]["scale_factor"] == 1.000025
    assert run(app, key, "撤销")["current"] == updated
    assert run(app, key, "撤销")["current"] == original
    fresh = run(app, key, REQUEST + "，比例因子为0.9996", points())["current"]
    assert fresh["origins"]["scale_factor"]["quote"] == "比例因子为0.9996"
    trace = run(app, key, "查看版本树")["entries"][-1]
    assert trace["branchParams"][-1]["scale_factor"] == 0.9996


@pytest.mark.parametrize("bad", [False, "1", 0, -1, float("inf")])
def test_K02_01_invalid_scale(bad):
    assert execute("crs.custom", Q | {"scale_factor": bad}, points()).error == "params"


def test_K02_01_K03_01_scale_units():
    from sa_tools.registry import describe

    props = describe("crs.custom")["schema"]["properties"]
    assert props["scale_factor"]["x-unit"] == "1"
