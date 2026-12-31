"""An old or overlapping selection keeps its own source order across a project copy."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import box, layer
from test_lineage import run


def test_K01_04_K07_06_K11_03_reference_order_before_and_after_a_new_dataset(tmp_path):
    folder = tmp_path / "两处参照.smartapp"
    app = Service(Project(folder))
    key = app.db.create()
    plots = layer("地块", "Polygon", [box(500300)])
    typed = "离学校500米以内的地块有哪些"
    first = layer("学校", "Polygon", [box(502000), box(500000), box(500600)])
    old = run(app, key, typed, [first, plots])["current"]
    enclosing = [
        [[500200, 3299900], [500500, 3299900], [500500, 3300200], [500200, 3300200], [500200, 3299900]]
    ]
    second = layer("学校", "Polygon", [enclosing, box(502000)])
    new = run(app, key, typed, [plots, second])["current"]
    assert old["version"] == 1 and new["version"] == 2
    copy = shutil.copytree(folder, tmp_path / "同名不同内容.smartapp")
    other = Service(Project(copy))
    for text, file_number, feature, metres in [
        ("第1版的地块0离学校多远", 1, 2, 200),
        ("地块0的距离是多少", 2, 1, 0),
    ]:
        state = run(other, key, text)
        assert state["current"] == new
        item = state["entries"][-1]
        result = item["parcelLookup"]
        assert result["referenceFile"]["position"] == file_number
        assert result["referenceFeature"] == feature and result["row"]["distance"] == metres
        assert f"第 {feature} 个地物" in item["answer"]
        assert ("并列" in item["answer"]) == (metres == 200)
    assert run(other, key, "撤销")["current"] == old
    assert run(other, key, "地块0的距离是多少")["entries"][-1]["parcelLookup"]["referenceFeature"] == 2
    assert run(other, key, "重做")["current"] == new
    assert len(app.db.read(key)["entries"]) == 2
