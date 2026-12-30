"""Missing geometry is distinct from open or invalid polygon rings."""

import json

import pytest
from sa_tools.registry import execute
from test_gis import Q, files


def damage(geometry):
    site, doc = files()
    data = json.loads(doc.content)
    target = data["features"][1]
    target["id"] = "PRIVATE-PARCEL"
    if geometry == "missing":
        del target["geometry"]
    else:
        target["geometry"] = geometry
    doc.content = json.dumps(data)
    return [site, doc]


@pytest.mark.parametrize(
    "geometry,term",
    [
        ("missing", "缺少 geometry"),
        (None, "空几何"),
        ([], "几何记录"),
        ({}, "缺少几何类型"),
        ({"type": "PRIVATE"}, "不支持"),
        ({"type": "LineString"}, "缺少坐标"),
        ({"type": "MultiLineString", "coordinates": []}, "缺少坐标"),
        ({"type": "MultiPoint", "coordinates": None}, "缺少坐标"),
        ({"type": "Point", "coordinates": []}, "缺少坐标"),
        ({"type": "MultiPolygon", "coordinates": []}, "面为空"),
    ],
)
def test_K01_03_K18_03_explain_missing_feature_without_private_label(geometry, term):
    site, doc = damage(geometry)
    before = doc.content
    reply = execute("data.parcel_check", {}, [doc])
    assert reply.error == "geometry" and not reply.result
    (message,) = reply.notices
    assert "第 2 个要素" in message and term in message
    assert "PRIVATE" not in message and "500700" not in message
    for command in ("gis.buffer", "gis.near"):
        blocked = execute(command, Q, [site, doc])
        assert blocked.error == "geometry" and blocked.notices == [message] and not blocked.result
    for command in ("data.summary", "data.check"):
        info = execute(command, {}, [doc]).result["layers"][0]
        assert info["issues"] == ["geometry"] and info["detail"] == message
    assert doc.content == before
