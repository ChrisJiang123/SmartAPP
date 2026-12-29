"""Retain every original coordinate when a parcel crosses a validation block."""

import pytest
from sa_data import memory, parcel_geometry
from sa_data.parcel_geometry import polygon
from sa_tools.registry import execute
from test_gis import Q, box, layer


def dense(n=100_001):
    return [[500000 + 100 * i / n, 3300000] for i in range(n)] + [
        [500100, 3300000],
        [500100, 3300100],
        [500000, 3300100],
        [500000, 3300000],
    ]


def test_K01_03_K18_03_large_boundary_is_not_simplified():
    ring = dense()
    geo = {"type": "Polygon", "coordinates": [ring]}
    result = polygon(geo, "甲", 1)
    assert result.area == 10000 and len(result.exterior.coords) == len(ring)
    assert list(result.exterior.coords) == list(map(tuple, ring))
    site = layer("学校", "Point", [[500040, 3300040]])
    record = layer("地块", "Polygon", [[ring]])
    original = record.content
    compact = layer("地块", "Polygon", [box(500000)])
    for data in (record, compact):
        report = execute("gis.near", Q, [site, data])
        assert report.error is None and report.result["count"] == 1
        assert report.result["mu"] == 15
        assert report.result["rows"][0]["distance"] == 0
    assert record.content == original


def test_K01_03_multi_part_budget_includes_holes_and_islands():
    outer = dense(99_990)
    hole = [
        [500020, 3300020],
        [500030, 3300020],
        [500030, 3300030],
        [500020, 3300030],
        [500020, 3300020],
    ]
    geo = {"type": "MultiPolygon", "coordinates": [[outer, hole], box(500200)]}
    result = polygon(geo, "测试", 1)
    assert result.area == 19900 and len(result.geoms) == 2
    assert len(result.geoms[0].interiors) == 1
    assert list(result.geoms[0].interiors[0].coords) == list(map(tuple, hole))


@pytest.mark.parametrize("i", [99999, 100000, 100001])
def test_K01_03_report_original_positions_across_validation_blocks(i):
    ring = dense()
    ring[i][0] = False
    item = layer("地块", "Polygon", [[ring]])
    report = execute("data.parcel_check", {}, [item])
    assert report.error == "geometry"
    assert f"第 {i + 1} 个位置" in report.notices[0] and "数值" in report.notices[0]


@pytest.mark.parametrize("lack", [True, False])
def test_K01_03_K18_03_budget_before_native_geometry(monkeypatch, lack):
    def spare():
        if lack:
            return 1024
        raise OSError()

    monkeypatch.setattr(memory, "available", spare)
    monkeypatch.setattr(parcel_geometry, "shape", lambda *_: pytest.fail("allocation attempted"))
    item = layer("甲", "Polygon", [[dense()]])
    report = execute("data.parcel_check", {}, [item])
    assert report.error == "geometry" and not report.result
    assert "内存" in report.notices[0] and "第 1 个要素" in report.notices[0]
    assert ("字节" in report.notices[0]) == lack
