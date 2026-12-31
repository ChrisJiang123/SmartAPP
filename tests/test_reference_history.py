"""A question about an earlier version must identify the earlier source, not today's."""

import shutil

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import files
from test_lineage import run
from test_parcel_lookup import NEAR


def test_K01_04_K07_06_K18_03_reference_follows_input_changes_and_reopen(tmp_path):
    original = tmp_path / "原址.smartapp"
    app = Service(Project(original))
    key = app.db.create()
    source = files()
    first = run(app, key, NEAR, source[::-1])
    old = first["current"]
    assert "水源.geojson" in first["entries"][-1]["answer"]
    assert "地块.geojson" not in first["entries"][-1]["answer"]
    wide = run(app, key, "改成800米")["current"]
    renamed = run(app, key, "把标题改成学校位置")["current"]
    assert renamed["query"]["title"] == "学校位置" and renamed["referenceFile"] == old["referenceFile"]
    assert wide["version"] == 2 and renamed["version"] == 3
    new_source = files()
    new_source[0].name = "村  东.geojson"
    current = run(app, key, "500米以内的地块有哪些", new_source)["current"]
    assert current["version"] == 4
    copied = shutil.copytree(original, tmp_path / "新址.smartapp")
    other = Service(Project(copied))
    for text, position, name, metres in [
        ("第1版的地块0离水源多远", 2, "水源.geojson", 500),
        ("第2版的地块1的距离是多少", 2, "水源.geojson", 700),
        ("第3版的地块0的距离是多少", 2, "水源.geojson", 500),
        ("地块0的距离是多少", 1, "村  东.geojson", 500),
    ]:
        result = run(other, key, text)
        latest = result["entries"][-1]
        assert result["current"] == current and "学校" not in latest["answer"]
        assert name in latest["answer"] and f"第 {position} 份" in latest["answer"]
        assert f"最近距离为 {metres}" in latest["answer"]
        assert latest["parcelLookup"]["referenceFile"] == {"position": position, "name": name}
    assert run(other, key, "撤销")["current"] == renamed
    assert "水源.geojson" in run(other, key, "地块0的距离是多少")["entries"][-1]["answer"]
    assert run(other, key, "重做")["current"] == current
    assert "audit" in run(other, key, "核对本次对话")["entries"][-1]
    assert len(app.db.read(key)["entries"]) == 4


@pytest.mark.parametrize("request_text", ["500米以内的地块有哪些", "半径800米缓冲区"])
def test_K07_06_K18_03_two_equal_names_use_the_input_position(tmp_path, request_text):
    app = Service(Project(tmp_path / "同名文件.smartapp"))
    source = files()
    for item in source:
        item.name = "村级要素.geojson"
    for position in (1, 2):
        key = app.db.create()
        initial = run(app, key, request_text, source if position == 1 else source[::-1])
        assert initial["current"]["count"] >= 1
        entry = run(app, key, "地块0的距离是多少")["entries"][-1]
        assert "村级要素.geojson" in entry["answer"] and f"第 {position} 份" in entry["answer"]
        assert "水源" not in entry["answer"] and "500" in entry["answer"]
        assert "村级要素" not in run(app, key, "地块0的面积是多少")["entries"][-1]["answer"]
