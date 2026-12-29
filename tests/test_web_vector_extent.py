"""Web Mercator inputs must be checked before inverse projection normalizes longitude."""

import math

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import Q, layer
from test_lineage import run

LIMIT = math.pi * 6378137
EAST = 12690422
NORTH = 3320000
OUTSIDE = 38500000


def web_pair(east, north=NORTH):
    corners = [(-200, -200), (200, -200), (200, 200), (-200, 200), (-200, -200)]
    ring = [[east + de, north + dn] for de, dn in corners]
    return [
        layer("学校", "Point", [[east, north]], 3857),
        layer("地块", "Polygon", [[ring]], 3857),
    ]


def request(target):
    return f"源 EPSG:3857，计算投影 EPSG:{target}，学校周边做100米缓冲区，按地块统计覆盖面积。"


@pytest.mark.parametrize("sign", [-1, 1])
def test_K02_02_K18_03_inclusive_limit(sign):
    east = sign * LIMIT
    result = execute("data.check", {}, [web_pair(east, 0)[0]])
    assert not result.error and not result.result["issues"]
    assert result.result["layers"][0]["bounds"] == [east, 0, east, 0]
    assert not execute("data.check", {}, web_pair(sign * (LIMIT - 201))).result["issues"]


@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("far", [False, True])
def test_K02_02_K01_03_web_input_identifies_offending_layer(sign, index, far):
    east = sign * (OUTSIDE if far else LIMIT + (1 if index == 0 else -1))
    file = web_pair(east)[index]
    check = execute("data.check", {}, [file])
    data = check.result["layers"][0]
    assert data["issues"] == ["web_extent"]
    assert file.name in data["detail"] and "源投影适用区域" in data["detail"]
    assert "EPSG:3857" in data["detail"]
    assert not any("点坐标超出" in note for note in check.notices)


@pytest.mark.parametrize("target,role", [(3857, "计算"), (32650, "源")])
@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("sign", [-1, 1])
def test_K02_02_K18_03_wrap_does_not_create_a_result(tmp_path, target, role, index, sign):
    files = web_pair(EAST)
    files[index] = web_pair(sign * (LIMIT + (1 if index == 0 else -1)))[index]
    reply = execute("gis.buffer", Q | {"source": 3857, "epsg": target}, files)
    assert reply.error == "web_extent" and not reply.result
    app = Service(Project(tmp_path / "图面范围.smartapp"))
    stop = run(app, app.db.create(), request(target), files)
    answer = stop["entries"][-1]["answer"]
    assert stop["current"] is None
    assert files[index].name in answer and "EPSG:3857" in answer
    assert role + "投影适用区域" in answer


def test_K02_02_K18_03_overlapping_outside_layers_do_not_replace_history(tmp_path):
    path = tmp_path / "地块范围.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    first = run(app, key, request(3857), web_pair(EAST))
    assert first["current"]["version"] == 1
    stopped = run(Service(Project(path)), key, request(3857), web_pair(OUTSIDE))
    assert stopped["current"] == first["current"]
    assert "计算投影适用区域" in stopped["entries"][-1]["answer"]
