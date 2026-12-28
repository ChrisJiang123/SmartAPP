import json

import pytest
import shapely as sh
from sa_data.parcel_geometry import overlap, polygon
from sa_tools.registry import execute
from test_change import pair
from test_gis import Q, box, files, layer
from test_gpkg_parcels import inputs
from test_zonal import PARAMS, parcels


def invalid(rings, multi=False):
    site, shape = files()
    raw = json.loads(shape.content)
    g = raw["features"][1]["geometry"]
    if multi:
        g.update(type="MultiPolygon", coordinates=[box(500700), rings])
    else:
        g["coordinates"] = rings
    raw["features"][1]["id"] = "隐私编号"
    shape.content = json.dumps(raw)
    return [site, shape]


def crossing():
    return invalid(
        [[[500001, 3300001], [500090, 3300090], [500090, 3300001], [500001, 3300090], [500001, 3300001]]]
    )


@pytest.mark.parametrize(
    "rings,multi,terms",
    [
        ([[]], False, ("外环", "为空")),
        ([[[0, 0], [0, 1], [0, 0]]], False, ("外环", "4")),
        ([[[0, 0], [0, 1], [1, 1], [0, 2]]], True, ("第 2 部分", "外环", "闭合")),
        (
            [*box(500000), [[0, 0], [0, 1], [1], [0, 0]]],
            True,
            ("第 2 部分", "第 1 个内环", "第 3 个", "二维"),
        ),
        ([[[0, 0], [0, 1], [True, 1], [0, 0]]], False, ("第 3 个", "数值")),
        ([*box(500000), *box(600000)], False, ("内环", "外部")),
        ([], True, ("第 2 部分", "为空")),
    ],
)
def test_K01_03_first_issue_locates_part_ring_and_vertex(rings, multi, terms):
    site, shape = invalid(rings, multi)
    original = shape.content
    report = execute("gis.buffer", Q, [site, shape])
    assert report.error == "geometry" and not report.result
    text = report.notices[0]
    assert "第 2 个要素" in text and all(part in text for part in terms)
    assert "隐私编号" not in text and shape.content == original
    for cmd in ("data.check", "data.summary"):
        outcome = execute(cmd, {}, [shape])
        assert outcome.result["layers"][0]["detail"] == text


@pytest.mark.parametrize(
    "geometry",
    [
        None,
        {},
        {"type": "LineString", "coordinates": [[500001, 3300001]]},
        {"type": "MultiPoint", "coordinates": [[500001, 3300001], [500002]]},
        {"type": "Point", "coordinates": [500001, True]},
    ],
)
def test_K01_03_malformed_feature_reports_geometry_position(geometry):
    file = files()[1]
    source = json.loads(file.content)
    source["features"][1]["geometry"] = geometry
    file.content = json.dumps(source)
    checked = execute("data.check", {}, [file])
    assert checked.result["issues"] == ["geometry"]
    detail = checked.result["layers"][0]["detail"]
    assert "第 2 个要素" in detail and "500001" not in detail


def test_K18_03_raw_topology_reason_never_discloses_coordinates():
    data = crossing()
    report = execute("gis.near", Q, data)
    assert report.error == "geometry" and not report.result
    assert "自相交" in report.notices[0] and "第 2 个要素" in report.notices[0]
    assert not any(x in str(report) for x in ("5000", "3300", "隐私编号", "GEOS"))


def test_K01_03_feature_vertex_budget_applies_across_parts():
    # Match the legacy 100,000-coordinate resource bound before constructing a geometry.
    data = invalid([[[0, 0]] * 99996], True)
    report = execute("gis.near", Q, data)
    assert report.error == "geometry" and "100000" in report.notices[0]


def test_K01_03_overlap_locations_allow_edges_and_vertices():
    site = files()[0]
    clean = layer("边界", "Polygon", [box(500000), box(500100)])
    assert not execute("gis.buffer", Q, [site, clean]).error
    invalid = layer("重叠", "Polygon", [box(500000), box(500100), box(500050)])
    report = execute("gis.buffer", Q, [site, invalid])
    assert report.error == "overlap"
    text = report.notices[0]
    assert "第 1 个" in text and "第 3 个" in text
    assert execute("data.check", {}, [invalid]).result["layers"][0]["detail"] == text
    zones = parcels([(0, -20, 25, 0), (20, -20, 40, 0)])
    blocked = execute("rs.zonal", PARAMS, [*pair(), zones])
    assert blocked.error == "overlap" and "第 2 个" in blocked.notices[0]


def test_K01_03_gpkg_describes_row_order_in_overlap():
    data = inputs("UPDATE uncovered SET geom=(SELECT geom FROM uncovered WHERE fid=1) WHERE fid=2;")
    report = execute("gis.buffer", Q, data)
    assert report.error == "overlap"
    text = report.notices[0]
    assert "主键" in text and "第 1 行" in text and "第 2 行" in text


@pytest.mark.parametrize("shell_order", [1, -1])
@pytest.mark.parametrize("hole_order", [1, -1])
def test_K18_03_original_ring_order_and_touching_parts(shell_order, hole_order):
    outer = [[0, 0], [40, 0], [40, 40], [0, 40], [0, 0]][::shell_order]
    hole = [[5, 5], [15, 5], [15, 15], [5, 15], [5, 5]][::hole_order]
    small = [[50, 0], [60, 0], [60, 10], [50, 10], [50, 0]]
    obj = {"type": "MultiPolygon", "coordinates": [[outer, hole], [small]]}
    before = json.dumps(obj)
    multi = polygon(obj, "地块", 3)
    first, second = multi.geoms
    assert (multi.area, first.area, second.area) == (1600, 1500, 100)
    assert list(first.exterior.coords) == list(map(tuple, outer))
    assert list(first.interiors[0].coords) == list(map(tuple, hole))
    assert json.dumps(obj) == before
    for neighbor in (sh.box(5, 5, 15, 15), sh.box(40, 0, 50, 40), sh.box(60, 10, 65, 20)):
        assert overlap([multi, neighbor], "地块") is None


def test_K18_03_big_endian_geopackage_without_envelope():
    poly = sh.MultiPolygon([sh.box(500000, 3300000, 500100, 3300100)])
    blob = b"GP\x00\x00" + (4547).to_bytes(4, "big") + sh.to_wkb(poly, byte_order=0, flavor="iso")
    docs = inputs(f"UPDATE uncovered SET geom=x'{blob.hex()}' WHERE fid=1;")
    result = execute("gis.buffer", Q, docs)
    assert result.error is None and result.result["covered"] == 20000


def test_K01_03_empty_gpkg_component_cannot_be_silently_dropped():
    # Header (40 bytes), little-endian multipolygon, then one empty and one valid component.
    doc = inputs(
        "UPDATE uncovered SET geom=CAST(substr(geom,1,45)||x'02000000010300000000000000'||substr(geom,50) AS BLOB) WHERE fid=2;"
    )
    reply = execute("gis.buffer", Q, doc)
    assert reply.error == "gpkg_input" and not reply.result
    assert "第 2 行第 1 部分" in reply.notices[0]
