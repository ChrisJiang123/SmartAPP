"""Exercise the same split for map, coverage and residual polygon layers."""

import base64
import math

import pytest
import shapely as sh
from sa_data.buffer_geometry import partition, polygon_parts, remainder
from sa_spec.models import Issue
from sa_tools.registry import execute
from shapely.geometry import GeometryCollection, LineString, MultiPolygon, Point, Polygon, box
from test_coverage_export import covered
from test_gis import Q, layer
from test_uncovered import inspect


def test_K18_03_nested_non_area_contacts_keep_only_polygons():
    first = box(1, 1, 2, 2)
    second = MultiPolygon([box(3, 3, 4, 4), box(5, 5, 7, 7)])
    items = GeometryCollection(
        [Point(), first, GeometryCollection([LineString([(0, 0), (0, 2)]), second])]
    )
    assert [p.area for p in polygon_parts(items)] == [1, 1, 4]
    assert polygon_parts(Polygon()) == []
    assert remainder(10, math.nextafter(10, math.inf)) == 0
    with pytest.raises(Issue):
        remainder(10, 11)


@pytest.mark.parametrize("export", [True, False])
def test_K18_03_order_is_snapshot_and_contacts_have_no_coverage(export):
    hole = box(-2, -2, 2, 2)
    ring = Polygon(box(-20, -20, 20, 20).exterior, [hole.exterior])
    parcels = {"B": ring, "A": hole, "C": box(30, 1, 31, 2)}
    split = partition([Point(0, 0)] * 2, parcels, 10, export_uncovered=export)
    parcels.clear()
    assert tuple(p.key for p in split.parts) == ("B", "A", "C")
    assert split.parts[0].remaining == pytest.approx(1600 - split.zone.area)
    assert split.parts[1].uncovered is None and split.parts[2].coverage is None
    assert (split.parts[2].uncovered is not None) == export
    with pytest.raises(AttributeError):
        object.__setattr__(split.parts[0], "area", -1)


def crossing():
    lines = layer(
        "河流",
        "LineString",
        [
            [[499992, 3300000], [500002, 3300000]],
            [[499998, 3300000], [500008, 3300000]],
        ],
    )
    square = box(499996, 3299996, 500004, 3300004)
    return [lines, layer("地块", "Polygon", [sh.geometry.mapping(square)["coordinates"]])]


def test_K18_03_two_overlapping_line_buffers_rejoin_the_original_parcel():
    data = crossing()
    cut = execute("gis.buffer", Q | {"radius": 2, "export_coverage": True}, data).result
    rest = execute("gis.buffer", Q | {"radius": 2, "export_uncovered": True}, data).result
    assert cut["rows"] == rest["rows"]
    assert cut["area"] == 64 and cut["covered"] == cut["remaining"] == 32
    assert cut["zoneArea"] == pytest.approx(64 + 512 * math.sin(math.pi / 128), abs=1e-7)
    cover = sh.from_wkb(covered(base64.b64decode(cut["geopackage"]))[0][2][40:])
    leftover = sh.from_wkb(inspect(base64.b64decode(rest["geopackage"]))[0][1][40:])
    assert len(leftover.geoms) == 2 and cover.intersection(leftover).area == 0
    assert cover.union(leftover).equals(box(499996, 3299996, 500004, 3300004))


def test_K18_03_empty_side_keeps_the_union_without_inventing_rows():
    res = execute("gis.buffer", Q | {"side": "west", "radius": 2}, crossing()).result
    assert res["rows"] == [] and res["area"] == res["remaining"] == res["covered"] == 0
    assert res["outside"] == res["zoneArea"] > 0 and not res["parcels"][0]["hit"]
