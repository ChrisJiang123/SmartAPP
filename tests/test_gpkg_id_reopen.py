"""Layer and field choices belong to each version, even in a copy of one multi-layer file."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_gpkg_parcels import inputs, multiple
from test_identifier_columns import AROUND
from test_lineage import run


def test_K01_04_K07_06_K11_03_the_same_package_with_two_layer_choices(tmp_path):
    path = tmp_path / "地块图层.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    package = multiple()
    source = package.content
    layers = [inputs()[0], package]

    def select(layer, field):
        assert run(app, key, AROUND, layers)["pending"]
        assert run(app, key, layer)["pending"]
        return run(app, key, field)["current"]

    first = select("田块", "宗地号")
    assert first["version"] == 1
    reply = run(app, key, "地块“地-001”的编号用的是哪个字段")["entries"][-1]
    assert "宗地号" in reply["answer"]
    second = select("uncovered", "fid")
    assert second["version"] == 2 and package.content == source
    other = Service(Project(shutil.copytree(path, tmp_path / "两次选择.smartapp")))
    assert other.db.read(key)["entries"][3] == reply

    def lookup(question, layer, field, current):
        state = run(other, key, question)
        assert state["current"] == current and not state["pending"]
        entry = state["entries"][-1]
        source = entry["parcelLookup"]["identifierSource"]
        assert source["layer"] == layer and source["field"] == field
        assert source["feature"] == 2 and source["orderBy"] == "fid"
        assert f"“{layer}”图层，编号字段为“{field}”" in entry["answer"]

    lookup("第1版的地块“地-002”的编号来源", "田块", "宗地号", second)
    lookup("2号地块编号来自哪个字段", "uncovered", "fid", second)
    assert run(other, key, "撤销")["current"] == first
    lookup("地块“地-002”编号取自哪列", "田块", "宗地号", first)
    assert run(other, key, "重做")["current"] == second
    lookup("地块2的编号从哪来", "uncovered", "fid", second)
    assert run(other, key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 2
    assert len(app.db.read(key)["entries"]) == 7
