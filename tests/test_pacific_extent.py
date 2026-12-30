"""Distinguish excessive projected distance from ordinary coverage and valid wrapping."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_buffer_guide import layers
from test_gis import Q
from test_lineage import run


@pytest.mark.parametrize("code", [3832, 3395])
@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("index", [0, 1])
def test_K02_02_K18_03_identify_the_layer_before_wrapping(code, sign, index):
    pair = layers(code, 500000, 3320000)
    item = layers(code, sign * 38500000, 3320000)[index]
    pair[index] = item
    source = item.content
    check = execute("data.check", {}, [item])
    (row,) = check.result["layers"]
    assert row["issues"] == ["crs"] and "calculationBounds" not in row
    message = row["detail"]
    for field in (item.name, f"EPSG:{code}", "东坐标", "单位", "折回"):
        assert field in message
    assert all(word not in message for word in ("38500000", "3320000", "带号"))
    direct = execute("gis.buffer", Q | {"source": code, "epsg": code}, pair)
    assert direct.error == "crs" and not direct.result and direct.notices == [message]
    if index:
        parcel = execute("data.parcel_check", {}, [item])
        assert parcel.error == "crs" and parcel.notices == [message]
    assert item.content == source


@pytest.mark.parametrize("side", [-1, 1])
def test_K01_03_K02_02_outside_pacific_area_is_not_a_second_world(side):
    # EPSG:3832 is centered at 150 E. These source points are in Europe.
    origin = layers(4326, side * 10, 30)
    result = execute("gis.buffer", Q | {"source": 4326, "epsg": 3832}, origin)
    assert result.error == "crs" and not result.result
    (message,) = result.notices
    assert all(term in message for term in ("EPSG:4326", "EPSG:3832", "计算投影"))
    assert "带号" not in message and "折回" not in message


def test_K03_04_K18_03_corrected_upload_keeps_the_previous_map(tmp_path):
    service = Service(Project(tmp_path / "日界线核对.smartapp"))
    key = service.db.create()
    original = run(service, key, "用示例数据试试")
    text = "学校周边100米缓冲区，源 EPSG:3832，计算投影 EPSG:3832"
    invalid = run(service, key, text, layers(3832, 38500000, 3320000))
    assert invalid["current"] == original["current"]
    assert "东坐标" in invalid["entries"][-1]["answer"]
    assert "折回" in invalid["entries"][-1]["answer"]
    fixed = run(service, key, text, layers(3832, 500000, 3320000))
    assert fixed["current"]["version"] == 2 and fixed["current"]["crs"] == 3832
    assert run(service, key, "撤销")["current"] == original["current"]
