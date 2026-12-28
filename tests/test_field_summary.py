"""Point to the first affected features without copying attribute values into notices."""

import json

import pytest
from sa_tools.registry import execute
from test_csv_points import table
from test_gis import layer


def features(*rows):
    f = layer("测点", "Point", [[500000 + i, 3300000] for i in range(len(rows))])
    obj = json.loads(f.content)
    for entry, fields in zip(obj["features"], rows, strict=True):
        entry["properties"] = fields
    f.content = json.dumps(obj)
    return f


@pytest.mark.parametrize("command", ["data.summary", "data.check"])
def test_K01_03_missing_fields_and_empty_values_count_rows_without_content(command):
    source = features(
        {"类型": "内部备注", "分区": 0},
        {"类型": False},
        {"类型": "　", "分区": None},
        {"类型": "内部备注", "分区": 3, "补充": "原表内容"},
    )
    before = source.content
    r = execute(command, {}, [source])
    info = r.result["layers"][0]
    assert set(r.result["issues"]) == {"fields", "nulls"}
    assert info["attributes"] == {
        "columns": 3,
        "missingRows": 3,
        "firstMissing": 1,
        "emptyRows": 1,
        "firstEmpty": 3,
    }
    detail = "".join(info["notes"])
    assert "第 1 个要素" in detail and "第 3 个要素" in detail
    assert "内部备注" not in str(r) and "原表内容" not in str(r) and source.content == before


def test_K01_03_zero_and_false_are_filled_even_if_fields_reordered():
    source = features({"甲": 0, "乙": False}, {"乙": 0, "甲": True})
    r = execute("data.summary", {}, [source])
    assert not r.result["issues"]
    stats = r.result["layers"][0]["attributes"]
    assert stats["columns"] == 2 and not stats["missingRows"] and not stats["emptyRows"]


def test_K01_03_point_table_unfilled_optional_field_located_by_feature():
    f = table("点号,东坐标,北坐标,EPSG,备注\n001,500000,3300000,4547,上午\n002,500001,3300000,4547,")
    result = execute("data.summary", {}, [f]).result
    assert result["issues"] == ["nulls"]
    assert result["layers"][0]["attributes"]["firstEmpty"] == 2
    assert "第 2 个要素" in result["layers"][0]["summary"]
