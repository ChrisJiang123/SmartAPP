"""A connected line or face must not jump to the far edge of a world map."""

import math

import pytest
from sa_tools.registry import execute
from test_gis import Q, box, layer

# WGS 84 / PDC Mercator. The 180th meridian is 30 degrees east of
# its central meridian. A 100 m square straddles that line.
DATE_LINE = 6378137 * math.pi / 6


def crossing():
    return [
        layer("学校", "Point", [[DATE_LINE - 20, 3300050]], 3832),
        layer("地块", "Polygon", [box(DATE_LINE - 50)], 3832),
    ]


@pytest.mark.parametrize("epsg", [3395, 3857])
def test_K02_02_K18_03_do_not_stretch_parcel_across_the_world(epsg):
    files = crossing()
    original = [f.content for f in files]
    grid = {"source": 3832, "epsg": epsg}
    blocked = execute("gis.buffer", Q | grid, files)
    assert blocked.error == "crs" and not blocked.result
    (message,) = blocked.notices
    for word in ("地块.geojson", "EPSG:3832", f"EPSG:{epsg}", "180°", "拆分"):
        assert word in message
    checked = execute("data.check", grid, files)
    site, parcel = checked.result["layers"]
    assert not site["issues"] and "calculationBounds" in site
    assert parcel["issues"] == ["crs"] and parcel["detail"] == message
    assert "calculationBounds" not in parcel
    single = execute("data.parcel_check", grid, files[1:])
    assert single.error == "crs" and single.notices == [message]
    assert [f.content for f in files] == original


def test_K02_02_K18_03_same_plane_keeps_area_and_interior_point():
    result = execute("gis.buffer", Q | {"source": 3832, "epsg": 3832}, crossing()).result
    (row,) = result["rows"]
    assert row["area"] == row["covered"] == 10000 and row["distance"] == 0


@pytest.mark.parametrize("epsg", [3395, 3857])
def test_K02_02_K18_03_do_not_join_opposite_ends_of_a_line(epsg):
    line = [[DATE_LINE - 10, 3300050], [DATE_LINE + 10, 3300050]]
    road = layer("河道", "LineString", [line], 3832)
    files = [road, layer("地块", "Polygon", [box(DATE_LINE - 350)], 3832)]
    direct = execute("gis.buffer", Q | {"source": 3832, "epsg": epsg}, files)
    assert direct.error == "crs" and "河道.geojson" in direct.notices[0]
    for kind, coords in (
        ("MultiPoint", line),
        ("MultiLineString", [[line[0], [DATE_LINE - 3, 3300000]], [line[1], [DATE_LINE + 3, 3300000]]]),
        ("MultiPolygon", [box(DATE_LINE - 150), box(DATE_LINE + 50)]),
    ):
        separate = layer("两侧", kind, [coords], 3832)
        checked = execute("data.check", {"source": 3832, "epsg": epsg}, [separate])
        (item,) = checked.result["layers"]
        assert not item["issues"] and "calculationBounds" in item


@pytest.mark.parametrize("source", [4326, 3395, 3857])
def test_K02_02_K18_03_converting_to_pacific_must_preserve_edges(source):
    # Both endpoints are in the Pacific CRS area, but a connected segment
    # in the source runs through Greenwich and leaves that area.
    offset = 170 if source == 4326 else 19000000
    joined = layer("河道", "LineString", [[[-offset, 1], [offset, 1]]], source)
    grid = {"source": source, "epsg": 3832}
    (report,) = execute("data.check", grid, [joined]).result["layers"]
    assert report["issues"] == ["crs"] and "180°" in report["detail"]
    separate = layer("测点", "MultiPoint", [[[-offset, 1], [offset, 1]]], source)
    (valid,) = execute("data.check", grid, [separate]).result["layers"]
    assert not valid["issues"] and valid["calculationCrs"] == 3832
