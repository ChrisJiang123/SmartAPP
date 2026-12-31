"""Read both edges in a copied project. Keep blocked input out of redo history."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_polygon_roles import polygon_files


def test_K01_04_K07_06_K11_03_polygon_reference_survives_history_and_project_copy(tmp_path):
    original = tmp_path / "面与面.smartapp"
    app = Service(Project(original))
    key = app.db.create()
    files = polygon_files("学校", "地块")[::-1]
    first = run(app, key, "离学校500米以内的地块有哪些", files)["current"]
    second = run(app, key, "改成300米")["current"]
    assert [first["count"], second["count"]] == [2, 1]
    copy = shutil.copytree(original, tmp_path / "另存.smartapp")
    other = Service(Project(copy))
    assert run(other, key, "撤销")["current"] == first
    for question, distance in [("地块1离学校多远", 400), ("第2版的地块0离学校多远", 200)]:
        state = run(other, key, question)
        assert state["current"] == first
        result = state["entries"][-1]["parcelLookup"]
        assert result["row"]["distance"] == distance
        assert result["referenceFile"] == {"position": 2, "name": "学校.geojson"}
        assert result["segment"]["reference"]["east"] == 500100
        assert result["segment"]["parcel"]["east"] == 500100 + distance
    conflict = run(other, key, "离水源500米以内的地块有哪些", polygon_files("学校", "河东地块"))
    assert conflict["current"] == first
    assert "分不清哪份是地块" in conflict["entries"][-1]["answer"]
    assert run(other, key, "重做")["current"] == second
    assert "audit" in run(other, key, "核对本次对话")["entries"][-1]
    assert len(app.db.read(key)["entries"]) == 2
