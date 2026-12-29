"""A valid directory cannot vouch for the rows in a chosen layer."""

import pytest
import shapely as sh
from sa_tools.registry import execute
from test_gis import Q
from test_gpkg_parcels import inputs


def sql(fault, big):
    marker = 0 if big else 1
    order = "big" if big else "little"
    ref = 4546 if fault == "crs" else 4547
    polygon = sh.box(500150, 3300000, 500160, 3300010)
    shape = sh.MultiPolygon([polygon])
    if fault == "empty":
        shape = sh.MultiPolygon([])
    if fault == "point":
        shape = sh.Point(500200, 3300100)
    if fault == "3d":
        shape = sh.force_3d(shape)
    if fault == "crossing":
        shape = sh.MultiPolygon(
            [
                sh.Polygon(
                    [
                        (500151, 3300011),
                        (500163, 3300025),
                        (500163, 3300011),
                        (500151, 3300025),
                        (500151, 3300011),
                    ]
                )
            ]
        )
    blob = (
        b"GP\x00"
        + bytes([marker | (16 if fault == "flag" else 0)])
        + ref.to_bytes(4, order)
        + sh.to_wkb(shape, byte_order=marker)
    )
    if fault == "header":
        blob = blob[:12]
    if fault == "trailing":
        blob += b"garbage"
    return f"UPDATE uncovered SET fid=-12,geom=x'{blob.hex()}',parcel_id='private-record' WHERE fid=2;"


@pytest.mark.parametrize("big", [False, True])
@pytest.mark.parametrize(
    "fault,reason",
    [
        ("empty", "面为空"),
        ("header", "几何头"),
        ("flag", "标记"),
        ("crs", "坐标参考编号"),
        ("point", "二维面"),
        ("3d", "二维面"),
        ("crossing", "自相交"),
        ("trailing", "二维面"),
    ],
)
def test_K01_03_K18_03_package_position_follows_primary_not_insertion_order(big, fault, reason):
    data = inputs(sql(fault, big))
    assert execute("data.gpkg_catalog", {}, data[1:]).result["catalog"]["candidates"] == 1
    checked = execute("data.parcel_check", {}, data[1:])
    assert checked.error == "gpkg_input"
    assert len(checked.notices) == 1
    detail = checked.notices[0]
    assert "主键" in detail and "第 1 行" in detail and reason in detail
    assert all(v not in detail for v in ("private-record", "50015", "33000", "-12"))
    for cmd in ("gis.near", "gis.buffer"):
        report = execute(cmd, Q, data)
        assert report.error == checked.error and report.notices == checked.notices and not report.result


@pytest.mark.parametrize(
    "expression,expected", [("'  '", ["第 1 行"]), ("' 001 '", ["第 1 行", "第 2 行"])]
)
def test_K01_03_gpkg_id_identifies_order_and_field(expression, expected):
    data = inputs(f"UPDATE uncovered SET fid=-12,parcel_id={expression} WHERE fid=2;")
    checked = execute("data.parcel_check", {}, data[1:])
    assert checked.error == "gpkg_identifier"
    assert all(v in checked.notices[0] for v in [*expected, "主键", "parcel_id"])
    assert execute("gis.buffer", Q, data).notices == checked.notices
    data[1].gpkg_id = "fid"
    assert execute("gis.buffer", Q, data).error is None
