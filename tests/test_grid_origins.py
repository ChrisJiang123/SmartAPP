"""The archived three-degree checks and the six-degree extension both use EPSG origins."""

import math

import pytest
from pyproj import CRS
from sa_crs import plane
from sa_spec.models import Issue

from tools import replay_migrated as replay


def test_K18_03_projection_suite_runs_directly_on_the_grid_rules():
    suite = replay.SUITES["test_core_projection.py"]
    assert suite.old == "from core.sg_crs.projected import "
    assert suite.new == "from sa_crs.plane import "
    assert suite.digest == "09939babb7f5ac32158bd3c086fc4f4759ae14d9573443d08a594af830b877f6"


@pytest.mark.parametrize("code", range(4491, 4555))
def test_K18_03_K02_02_exclusive_upper_edge_and_registration_for_every_stripe(code):
    crs = CRS.from_epsg(code)
    origin = {p.code: p.value for p in crs.coordinate_operation.params}
    east = origin["8806"]
    lo, hi = east - 500000, east + 500000
    plane.check_grid_range(crs, code, lo, math.nextafter(hi, -math.inf))
    for a, b in ((lo, hi), (math.nextafter(lo, -math.inf), lo + 1)):
        with pytest.raises(Issue, match="grid"):
            plane.check_grid_range(crs, code, a, b)
    # Even a valid central meridian must belong to this exact EPSG entry.
    wrong = plane.GridOrigin(
        central_meridian_deg=origin["8802"] + (3 if code >= 4513 else 6), false_easting_m=east
    )
    with pytest.raises(plane.GridDefinitionError):
        plane.check_grid(code, west_e=lo, east_e=lo + 1, origin=wrong, include_six_degree=True)


@pytest.mark.parametrize("bounds", [(1, 2, 1, 3), (1, 2, 3, 2), (2, 2, 1, 3), (1, 3, 2, 2)])
def test_K02_02_web_mercator_raster_requires_positive_span_on_both_axes(bounds):
    with pytest.raises(Issue, match="grid"):
        plane.check_extent(3857, bounds, raster=True)
    # A single vector feature can have an envelope of zero width or height.
    plane.check_extent(3857, (1, 2, 1, 2))
