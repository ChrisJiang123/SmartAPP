"""Keep adjacent parcel IDs distinct through the last character across reopen and revision."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_zonal import parcels
from test_zonal_lookup import ENVELOPES, ZONAL_ASK

PREFIX = "上游试验农场分区"


def named_zones(prefix):
    regions = parcels(ENVELOPES)
    source = json.loads(regions.content)
    for feature in source["features"]:
        if feature["id"] in ("5", "6"):
            feature["id"] = prefix + ("南" if feature["id"] == "5" else "北")
    regions.content = json.dumps(source, ensure_ascii=False)
    return [*pair(), regions]


@pytest.mark.parametrize("prefix", [PREFIX, (PREFIX * 10)[:79], "示范  区" + "田" * 73])
def test_K07_06_K11_03_K18_03_keep_the_end_of_each_number(tmp_path, prefix):
    path = tmp_path / "相邻地块.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    first = run(app, key, ZONAL_ASK, named_zones(prefix))["current"]
    for suffix, count in (("南", 0), ("北", 2)):
        name = prefix + suffix
        reply = run(app, key, f"地块“{name}”有几个无效像元")
        entry = reply["entries"][-1]
        assert reply["current"] == first
        assert entry["parcelLookup"]["id"] == name
        assert entry["parcelLookup"]["zoneCount"]["count"] == count
        assert f"“{name}”" in entry["answer"]
    again = Service(Project(path))
    assert again.state(key, strict_result=True)["entries"][-1]["parcelLookup"]["id"] == prefix + "北"
    latest = run(again, key, "阈值改成4")["current"]
    assert latest["version"] == 2
    old = run(again, key, f"第1版地块“{prefix}北”的变化面积是多少")
    entry = old["entries"][-1]
    assert old["current"] == latest and entry["parcelLookup"]["version"] == 1
    assert entry["parcelLookup"]["id"] == prefix + "北" and "没有有效像元" in entry["answer"]
