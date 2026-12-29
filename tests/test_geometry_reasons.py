"""Locate invalid positions without echoing source text or private coordinates."""

import json

import pytest
from sa_data.parcel_geometry import polygon
from sa_spec.models import DetailedIssue
from sa_tools.registry import execute
from test_gis import Q, box, files
from test_parcel_geometry import invalid


@pytest.mark.parametrize(
    "value,reason",
    [(False, "不是数值"), ("不公开的坐标", "不是数值"), (None, "不是数值"), (10**400, "数值范围")],
)
@pytest.mark.parametrize("index,axis", [(0, "东向"), (1, "北向")])
def test_K18_03_K01_03_inner_ring_preserves_reason_and_axis(value, reason, index, axis):
    rings = [*box(500000), *box(500001)]
    rings[1][1][index] = value
    site, shape = invalid(rings, multi=True)
    original = shape.content
    blocked = execute("gis.buffer", Q, [site, shape])
    assert blocked.error == "geometry" and not blocked.result
    text = blocked.notices[0]
    for word in ["第 2 个要素", "第 2 部分", "第 1 个内环", "第 2 个位置", axis, reason]:
        assert word in text
    assert not any(x in text for x in ["隐私编号", "不公开", "500001", "000000"])
    for name in ("data.check", "data.summary"):
        checked = execute(name, {}, [shape]).result["layers"][0]
        assert checked["detail"] == text
    assert shape.content == original


@pytest.mark.parametrize("invalid_number", [float("nan"), float("inf"), -float("inf")])
def test_K18_03_nonfinite_axis_is_distinct_inside_geometry_reader(invalid_number):
    rings = box(500000)
    rings[0][3][1] = invalid_number
    with pytest.raises(DetailedIssue) as issue:
        polygon({"type": "Polygon", "coordinates": rings}, "地块", 8)
    assert "第 4 个位置" in issue.value.notice
    assert "北向" in issue.value.notice and "非有限" in issue.value.notice


@pytest.mark.parametrize(
    "kind,points,terms",
    [
        ("Point", [500001, True], ["北向", "不是数值"]),
        ("MultiPoint", [[500001, 3300000], [None, 3300000]], ["第 2 个位置", "东向", "不是数值"]),
        ("LineString", [[500001, 3300000], [500002, 3300000, 28]], ["第 2 个位置", "维度不符", "二维"]),
        (
            "MultiLineString",
            [[[500000, 3300000], [500001, 3300000]], [[500002, 3300000], [500003, 10**400]]],
            ["第 2 部分", "第 2 个位置", "北向", "数值范围"],
        ),
    ],
)
def test_K18_03_K01_03_position_details_also_available_on_sites(kind, points, terms):
    site, parcel = files()
    source = json.loads(site.content)
    source["features"][0]["geometry"] = {"type": kind, "coordinates": points}
    site.content = json.dumps(source)
    report = execute("data.check", {}, [site])
    text = report.result["layers"][0]["detail"]
    assert "第 1 个要素" in text and all(word in text for word in terms)
    assert "50000" not in text and "3300000" not in text
    blocked = execute("gis.near", Q, [site, parcel])
    assert blocked.error == "geometry" and blocked.notices[0] == text
