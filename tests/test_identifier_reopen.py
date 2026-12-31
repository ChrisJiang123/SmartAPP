"""The same visible label on two maps can have different provenance."""

import json
import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_identifier_source import mixed_keys
from test_lineage import run
from test_parcel_lookup import NEAR


def explicit_name():
    items = mixed_keys()
    geo = json.loads(items[1].content)
    geo["features"][2]["properties"] = {"name": "3"}
    items[1].content = json.dumps(geo)
    return items[::-1]


def test_K01_04_K07_06_K11_03_same_number_can_change_source_across_versions(tmp_path):
    path = tmp_path / "地块来源.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    inputs = mixed_keys()
    before = inputs[1].content
    first = run(app, key, NEAR, inputs)["current"]
    original = run(app, key, "3号地块的编号是自动生成的吗")["entries"][-1]
    assert "临时编号" in original["answer"]
    second = run(app, key, NEAR, explicit_name())["current"]
    assert first["version"] == 1 and second["version"] == 2
    assert inputs[1].content == before
    other = Service(Project(shutil.copytree(path, tmp_path / "复查.smartapp")))
    assert other.db.read(key)["entries"][1] == original

    def check(words, current, version, slot, field):
        state = run(other, key, words)
        assert state["current"] == current and not state["pending"]
        entry = state["entries"][-1]
        lookup = entry["parcelLookup"]
        assert lookup["version"] == version and lookup["id"] == "3"
        assert lookup["identifierSource"] == {
            "name": "地块.geojson",
            "field": field,
            "position": slot,
            "feature": 3,
            "generated": field == "position",
            "trimmed": False,
        }
        assert ("临时编号" in entry["answer"]) == (field == "position")
        assert ("properties.name" in entry["answer"]) == (field == "properties.name")

    check("地块3的编号来源", second, 2, 1, "properties.name")
    check("第1版的地块3编号从哪来", second, 1, 2, "position")
    assert run(other, key, "撤销")["current"] == first
    check("3号地块的编号是怎么来的", first, 1, 2, "position")
    assert run(other, key, "重做")["current"] == second
    check("3号地块的编号是自动生成的吗", second, 2, 1, "properties.name")
    assert run(other, key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 2
    assert len(app.db.read(key)["entries"]) == 3
