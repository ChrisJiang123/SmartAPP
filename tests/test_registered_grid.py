"""Registered units, false eastings and antimeridian extents must agree."""

import math
from types import SimpleNamespace

import pytest
from pyproj import CRS
from sa_crs import plane
from sa_spec.models import Issue


@pytest.mark.parametrize(
    "bounds,lon,lat",
    [
        ((math.nan, -10, 120, 10), 110, 0),
        ((100, -10, math.nan, 10), 110, 0),
        ((-math.inf, -10, 120, 10), 110, 0),
        ((100, -10, 190, 10), 110, 0),
        ((-200, -10, 120, 10), 110, 0),
        ((100, -200, 120, 10), 110, 0),
        ((100, -10, 120, 95), 110, 0),
        ((170, -10, -170, 10), 540, 0),
        ((170, -10, -170, 10), -540, 0),
        ((170, -10, -170, 10), 0, 0),
        ((170, -10, -170, 10), 180, math.nan),
        ((170, 10, -170, -10), 180, 0),
    ],
)
def test_K02_02_K18_03_invalid_registration_cannot_look_like_a_wrapped_area(bounds, lon, lat):
    assert not plane.inside_area(bounds, lon, lat)


@pytest.mark.parametrize("lon", [170, 175, 180, -180, -175, -170])
def test_K02_02_preserve_antimeridian_inclusive_edges(lon):
    assert plane.inside_area((170, -10, -170, 10), lon, -10)
    assert plane.inside_area((170, -10, -170, 10), lon, 10)


@pytest.mark.parametrize("code", [4498, 4509, 4526, 4547])
@pytest.mark.parametrize(
    "kind",
    [
        "missing",
        "duplicate",
        "authority",
        "length",
        "extra",
        "zone",
        "prefix",
        "shift",
        "nonfinite",
        "missing-angle",
        "duplicate-angle",
        "angle",
        "other",
        "unknown",
        "not-number",
        "bool",
        "unitless",
        "null",
    ],
)
def test_K02_02_K18_03_parameter_record_must_match_its_role(code, kind):
    actual = CRS.from_epsg(code)
    relevant = {
        p.code: SimpleNamespace(auth_name=p.auth_name, code=p.code, unit_name=p.unit_name, value=p.value)
        for p in actual.coordinate_operation.params
        if p.code in {"8802", "8806"}
    }
    east, lon = relevant["8806"], relevant["8802"]
    params = [east, lon]
    west = east.value
    if kind == "missing":
        params.remove(east)
    if kind == "duplicate":
        params.append(east)
    if kind == "authority":
        east.auth_name = "local"
    if kind == "length":
        east.unit_name = "foot"
    if kind == "extra":
        params.append(SimpleNamespace(auth_name="EPSG", code="8806", unit_name="foot", value=0))
    if kind == "zone":
        east.value += 1000000
    if kind == "prefix":
        east.value = 500000 if east.value != 500000 else 38500000
    if kind == "shift":
        east.value += 1
    if kind == "nonfinite":
        east.value = math.inf
    if kind == "missing-angle":
        params.remove(lon)
    if kind == "duplicate-angle":
        params.append(lon)
    if kind == "angle":
        lon.unit_name = "radian"
    if kind == "other":
        lon.value += 3
    if kind == "unknown":
        lon.auth_name = None
    if kind == "not-number":
        lon.value = str(lon.value)
    if kind == "bool":
        east.value = True
    if kind == "unitless":
        del east.unit_name
    if kind == "null":
        east.value = None
    crs = SimpleNamespace(coordinate_operation=SimpleNamespace(params=params))
    with pytest.raises(Issue, match="grid"):
        plane.check_grid_range(crs, code, west, west + 40)


def centered(code):
    import base64
    import io

    import tifffile
    from pyproj import Transformer
    from test_ndvi import scene

    crs = CRS.from_epsg(code)
    area = crs.area_of_use
    x, y = Transformer.from_crs(crs.geodetic_crs, crs, always_xy=True, allow_ballpark=False).transform(
        (area.west + area.east) / 2, (area.south + area.north) / 2, errcheck=True
    )
    doc = scene(code=code)
    memory = io.BytesIO(base64.b64decode(doc.content))
    with tifffile.TiffFile(memory, mode="r+") as data:
        data.pages[0].tags[33922].overwrite((0.0, 0.0, 0.0, x - 10, y + 10, 0.0))
    doc.content = base64.b64encode(memory.getvalue()).decode()
    return doc


def test_K02_02_K18_03_all_cgcs_grid_families_reopen_with_the_same_index():
    from sa_tools.registry import execute

    for code in range(4491, 4555):
        r = execute("rs.ndvi", {}, [centered(code)])
        assert not r.error and r.result["crs"] == code
        assert r.result["readback"]["pixels"] == 4
        assert r.result["stats"]["mean"] == 0.125 and r.result["pixelArea"] == 100


@pytest.mark.parametrize("code", [4490, 4326])
def test_K02_02_geographic_coordinates_cannot_define_a_metric_grid(code):
    with pytest.raises(Issue, match="grid"):
        plane.check_grid_range(CRS.from_epsg(code), code, 114, 115)


@pytest.mark.parametrize("code,west", [(3857, 12500000), (3857, -3500000), (32650, 500000)])
def test_K18_03_other_projections_do_not_inherit_a_prefix(code, west):
    plane.check_grid_range(CRS.from_epsg(code), code, west, west + 40)
