"""Multi-point extents are not interchangeable with the corners of a projected rectangle."""

import pytest
from pyproj import CRS, Transformer
from sa_crs.points import EN, project_points, projection_parameters
from sa_spec.models import Issue
from sa_tools.registry import execute
from test_gis import layer


@pytest.mark.parametrize("code", range(4513, 4555))
def test_K02_02_K02_03_opposite_ends_of_strip(code):
    crs = CRS.from_epsg(code)
    west, south, east, north = crs.area_of_use.bounds
    # Interior samples near opposite edges. A projected rectangle includes unrelated corners.
    delta = 0.001
    original = [EN(west + delta, south + delta), EN(east - delta, north - delta)]
    target, error = project_points(4490, code, original)
    assert error < 0.1
    expected = Transformer.from_crs(4490, code, always_xy=True)
    for src, dst in zip(original, target, strict=True):
        e, n = expected.transform(src.east, src.north)
        assert abs(e - dst.east) < 0.0001 and abs(n - dst.north) < 0.0001
    file = layer("投影点", "Point", [[p.east, p.north] for p in target], code)
    assert execute("data.check", {}, [file]).result["issues"] == []
    inverse, error = project_points(code, 4490, target)
    assert error < 0.1 and len(inverse) == 2
    bad = EN(*expected.transform(west - delta, (south + north) / 2))
    with pytest.raises(Issue, match="source_extent"):
        project_points(code, 4490, [target[0], bad, target[1]])


def test_K02_02_reject_wrong_target_without_partial_result():
    meridian, prefix = projection_parameters(4547)
    params = {"meridian": meridian, "prefix": prefix, "title": "测点"}
    source = layer("点", "Point", [[112.501, 21.521], [115.499, 45.449]], 4490)
    assert execute("crs.project", params, [source]).result["count"] == 2
    bad = layer("点", "Point", [[114, 30], [115.501, 30]], 4490)
    result = execute("crs.project", params, [bad])
    assert result.error == "band" and not result.result and result.outcome == "projectUnchanged"
