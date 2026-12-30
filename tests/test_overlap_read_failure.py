"""A failed spatial index must not be reported as either a clean layer or an overlap."""

import pytest
import shapely as sh
from sa_tools.registry import execute
from test_change import pair
from test_gis import Q, box, files, layer
from test_gpkg_parcels import inputs
from test_zonal import PARAMS, parcels


def failing(*args, **kwargs):
    raise sh.errors.GEOSException("sensitive coordinate 500005")


@pytest.mark.parametrize("fault", ["build", "query", "relation"])
@pytest.mark.parametrize("kind", ["geojson", "gpkg", "zonal"])
def test_K18_03_K01_03_report_failure_without_geometry_or_partial_answer(monkeypatch, fault, kind):
    if kind == "geojson":
        batch = [files()[0], layer("边界", "Polygon", [box(500000), box(500100)])]
    elif kind == "gpkg":
        batch = inputs("UPDATE uncovered SET geom=(SELECT geom FROM uncovered WHERE fid=1) WHERE fid=2;")
    else:
        batch = [*pair(), parcels([(0, -20, 25, 0), (20, -20, 40, 0)])]
    if fault == "build":
        monkeypatch.setattr(sh, "STRtree", failing)
    elif fault == "query":
        monkeypatch.setattr(sh.STRtree, "query", failing)
    else:
        monkeypatch.setattr(sh.geometry.base.BaseGeometry, "relate_pattern", failing)
    doc = batch[-1]
    cmd, values = ("rs.zonal", PARAMS) if kind == "zonal" else ("gis.buffer", Q)
    reply = execute(cmd, values, batch)
    assert reply.error == "geometry" and not reply.result and not reply.choice
    (message,) = reply.notices
    assert doc.name in message and "无法核对" in message
    assert "500005" not in message and "内部重叠" not in message and "sensitive" not in message
    if fault == "query":
        assert "第 1" in message
    if fault == "relation":
        assert "第 1" in message and "2" in message
    report = execute("data.check", {}, [doc]).result["layers"][0]
    if kind == "gpkg":
        assert "仅核对目录，未读取要素" in report["summary"]
        if fault != "build":
            assert "按主键顺序" in message
    else:
        assert "geometry" in report["issues"] and "overlap" not in report["issues"]
        assert message in report["detail"]
    if kind != "zonal":
        checked = execute("data.parcel_check", {}, [doc])
        assert checked.error == "geometry" and checked.notices == [message]


def test_K18_03_index_query_order_does_not_change_first_pair(monkeypatch):
    original = sh.STRtree.query

    def reversed_order(index, geom, *args, **kwargs):
        return original(index, geom, *args, **kwargs)[::-1]

    monkeypatch.setattr(sh.STRtree, "query", reversed_order)
    doc = layer("边界", "Polygon", [box(500000), box(500120), box(500050), box(500025)])
    reply = execute("data.parcel_check", {}, [doc])
    assert reply.error == "overlap" and "第 1 个" in reply.notices[0] and "第 3 个" in reply.notices[0]
