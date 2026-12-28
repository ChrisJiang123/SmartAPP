"""An explicit ellipsoidal surface at a stated latitude. No orthometric height assumption."""

import json
import math

import pytest
from pyproj import CRS, Proj, Transformer
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_custom_projection import REQUEST, Q
from test_lineage import run
from test_projection import points

DECLARATION = "抵偿面椭球高300米，按纬度30度的高斯平均曲率半径"
SURFACE = {"gaussian_height": 300.0, "gaussian_latitude": 30.0}


@pytest.mark.parametrize(
    ("height", "latitude"), [(0.0, 30.0), (300.0, 30.0), (-20.0, 32.0), (2800.0, 38.5)]
)
def test_K02_01_K02_03_local_scale_matches_independent_curvatures(height, latitude):
    q = Q | {"gaussian_height": height, "gaussian_latitude": latitude}
    result = execute("crs.custom", q, points())
    assert not result.error
    local = result.result
    assert local["roundtripMm"] <= 0.1 and local["query"]["gaussian_latitude"] == latitude
    ellipsoid = CRS.from_epsg(4490).ellipsoid
    # PROJ returns meridional and parallel scale relative to the ellipsoid.
    # Derive M and N from the axes separately, independent of the implementation.
    a, b = ellipsoid.semi_major_metre, ellipsoid.semi_minor_metre
    phi = math.radians(latitude)
    denominator = math.hypot(a * math.cos(phi), b * math.sin(phi))
    north = a * a * b * b / denominator**3
    east = a * a / denominator
    k = (math.sqrt(north * east) + height) / math.sqrt(north * east)
    saved = CRS.from_wkt(local["customWkt"])
    factor = next(p.value for p in saved.coordinate_operation.params if p.code == "8805")
    assert abs(factor - k) < 1e-9
    projected = Proj(saved).get_factors(q["central"], latitude)
    assert abs(projected.meridional_scale - k) < 1e-9 and abs(projected.parallel_scale - k) < 1e-9
    reference = Transformer.from_pipeline(
        f"+proj=tmerc +ellps=GRS80 +lon_0=114.25 +k_0={k} +x_0=700000 +y_0=-1200"
    )
    for row, p in zip(local["rows"], json.loads(points()[0].content)["features"], strict=True):
        e, n = reference.transform(*p["geometry"]["coordinates"])
        assert math.hypot(e - row["east"], n - row["north"]) <= 0.0001
    assert "椭球高" in result.notices[0] and "高斯平均曲率半径" in result.notices[0]


@pytest.mark.parametrize(
    "changes",
    [
        {"gaussian_height": 300},
        {"gaussian_latitude": 30},
        SURFACE | {"scale_factor": 1.0},
        SURFACE | {"gaussian_height": -10000000},
        SURFACE | {"gaussian_latitude": 80},
        SURFACE | {"gaussian_height": True},
        SURFACE | {"gaussian_height": float("nan")},
    ],
)
def test_K02_02_no_incomplete_or_conflicting_surface(changes):
    result = execute("crs.custom", Q | changes, points())
    assert result.error and not result.result


def test_K02_01_K07_03_explicit_method_followup_sources_and_undo(tmp_path):
    app = Service(Project(tmp_path / "抵偿.smartapp"))
    key = app.db.create()
    base = run(app, key, REQUEST, points())["current"]
    result = run(app, key, DECLARATION)
    current = result["current"]
    assert "椭球高" in result["entries"][-1]["answer"] and current["version"] == 2
    assert current["rows"] != base["rows"]
    for name, v in SURFACE.items():
        assert current["query"][name] == v
        assert current["origins"][name]["turn"] == 2
    assert run(app, key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 2
    assert run(app, key, "撤销")["current"] == base


@pytest.mark.parametrize(
    "text",
    [
        "抵偿面300米",
        "抵偿面正常高300米，按纬度30度的高斯平均曲率半径",
        "抵偿面椭球高300米",
        DECLARATION + "，比例因子1.0",
    ],
)
def test_K02_01_do_not_guess_vertical_datum_or_method(tmp_path, text):
    app = Service(Project(tmp_path / "检查.smartapp"))
    state = run(app, app.db.create(), REQUEST + "，" + text, points())
    assert state["current"] is None and "抵偿" in state["entries"][-1]["answer"]


def test_K02_01_K03_01_scale_units():
    from sa_tools.registry import describe

    props = describe("crs.custom")["schema"]["properties"]
    assert props["scale_factor"]["x-unit"] == "1"
    assert props["gaussian_height"]["x-unit"] == "m"
    assert props["gaussian_latitude"]["x-unit"] == "degree"
