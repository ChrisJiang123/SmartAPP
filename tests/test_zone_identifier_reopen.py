"""A changed survey order can coexist with a stable, sorted zone ledger."""

import json
import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_zonal import parcels
from test_zonal_lookup import ENVELOPES, ZONAL_ASK, zone_map


def reordered_zones():
    layer = parcels(ENVELOPES)
    raw = json.loads(layer.content)
    raw["features"].reverse()
    for row in raw["features"]:
        row["properties"] = {"编号": " " + row.pop("id") + " "}
    layer.content = json.dumps(raw)
    return [layer, *pair()]


def test_K01_04_K07_06_K11_03_reopen_two_ledger_sources_and_keep_the_current_image(tmp_path):
    path = tmp_path / "地块原件.smartapp"
    app, key, first = zone_map(path)
    second = run(app, key, ZONAL_ASK, reordered_zones())["current"]
    assert second["version"] == 2 and second["zonal"]["rows"] == first["zonal"]["rows"]
    other = Service(Project(shutil.copytree(path, tmp_path / "分区副本.smartapp")))

    def check(words, current, version, feature, field):
        state = run(other, key, words)
        assert state["current"] == current and not state["pending"]
        item = state["entries"][-1]
        lookup = item["parcelLookup"]
        assert lookup["version"] == version and lookup["zone"]["area"] == 100
        origin = lookup["identifierSource"]
        assert origin["feature"] == feature and origin["field"] == field
        assert origin["position"] == (3 if version == 1 else 1)
        assert ("首尾空白" in item["answer"]) == (version == 2)

    check("第1版的地块5的编号从哪来", second, 1, 2, "id")
    check("地块5的编号来源", second, 2, 6, "properties.编号")
    assert run(other, key, "撤销")["current"] == first
    check("5号地块的编号取自哪一列", first, 1, 2, "id")
    assert run(other, key, "重做")["current"] == second
    check("5号地块的编号用的是哪个字段", second, 2, 6, "properties.编号")
    assert run(other, key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 2
    assert len(app.db.read(key)["entries"]) == 2
