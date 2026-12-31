"""Reopen one dialogue with the same parcel and two different kinds of sites."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import files
from test_lineage import run
from test_shp import point
from test_site_columns import sites


def test_K01_04_K01_05_K07_06_K11_03_source_type_and_input_order_follow_saved_map(tmp_path):
    path = tmp_path / "两组数据.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    plots = files()[1]
    assert run(app, key, "学校周边500米缓冲", [sites(), plots])["pending"]
    assert run(app, key, "测站编码")["pending"]
    assert run(app, key, "横距")["pending"]
    first = run(app, key, "纵距")["current"]
    assert run(app, key, "500米", [*point(), plots])["pending"]
    second = run(app, key, "GBK")["current"]
    assert first["version"] == 1 and second["version"] == 2
    other = Service(Project(shutil.copytree(path, tmp_path / "重开.smartapp")))

    def check(text, current, name, version, position):
        state = run(other, key, text)
        assert state["current"] == current and not state["pending"]
        item = state["entries"][-1]
        detail = item["parcelLookup"]
        assert detail["version"] == version and detail["referenceFile"]["name"] == name
        assert detail["referenceFile"]["position"] == position
        assert detail["segment"]["reference"] == {"east": 500000, "north": 3300000}
        assert "最近距离为 500 米" in item["answer"]

    check("第1版的地块0离学校多远", second, "学校.csv", 1, 1)
    check("地块0的距离是多少", second, "水源.shp", 2, 1)
    assert run(other, key, "撤销")["current"] == first
    check("地块0离学校多远", first, "学校.csv", 1, 1)
    assert run(other, key, "重做")["current"] == second
    origin = run(other, key, "地块0的编号从哪来")["entries"][-1]["parcelLookup"]["identifierSource"]
    assert origin["position"] == 5 and origin["layerPosition"] == 1
    assert run(other, key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 2
    assert len(app.db.read(key)["entries"]) == 6
