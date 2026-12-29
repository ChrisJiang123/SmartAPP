"""Follow projection and radius choices with the original coordinate pair and real coverage checks."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import box, layer
from test_lineage import run


def inputs(code, reverse=False, outside=False):
    east = 38500000 if code == 4526 else 500000
    if outside:
        east += 400000
    files = [
        layer("学校", "Point", [[east, 3300000]], code),
        layer("地块", "Polygon", [box(east)], code),
    ]
    return files[::-1] if reverse else files


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("direction", [0, 1])
@pytest.mark.parametrize("option", [0, 1])
@pytest.mark.parametrize("second", [4548, 4526])
def test_K18_03_K07_03_source_and_calculation_zone(tmp_path, reverse, direction, option, second):
    path = tmp_path / "坐标系.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    source, target = (second, 4547) if direction else (4547, second)
    files = inputs(source, reverse)
    before = [f.content for f in files]
    text = f"EPSG:4547、EPSG:{second}，学校周边2，按地块统计覆盖面积。"
    row = run(app, key, text, files)["entries"][-1]
    assert len(row["options"]) == 2
    selection = row["options"][direction]
    assert f"源 EPSG:{source}" in selection and f"计算投影 EPSG:{target}" in selection
    ask = run(Service(Project(path)), key, selection)["entries"][-1]
    assert ask["options"] == ["2米", "2000米"]
    assert ask["bufferRequest"]["source"] == source and ask["bufferRequest"]["epsg"] == target
    state = run(Service(Project(path)), key, ask["options"][option])
    assert [f.content for f in files] == before
    if second == 4548:
        assert state["current"] is None
        answer = state["entries"][-1]["answer"]
        assert files[0].name in answer and "适用范围" in answer
        assert f"计算投影 EPSG:{target}" in answer and f"EPSG:{source}" in answer
    else:
        result = state["current"]
        assert result["version"] == 1
        for name, value, turn in (
            ("source", source, 2),
            ("epsg", target, 2),
            ("radius", (2, 2000)[option], 3),
        ):
            assert result["query"][name] == value
            proof = result["origins"][name]
            assert proof["turn"] == turn and proof["quote"] in state["entries"][turn - 1]["user"]


@pytest.mark.parametrize("code", [4547, 4526])
@pytest.mark.parametrize("index", [0, 1])
def test_K01_03_K02_02_source_extent_is_separate_from_target(code, index):
    file = inputs(code, outside=True)[index]
    result = execute("data.check", {}, [file])
    info = result.result["layers"][0]
    assert info["issues"] == ["crs"]
    assert file.name in info["detail"] and f"EPSG:{code}" in info["detail"]
    assert "适用范围" in info["detail"] and "计算投影" not in info["detail"]
