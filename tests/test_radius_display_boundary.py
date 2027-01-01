"""Table formatting must never feed back into membership, measurement or undo."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import layer
from test_lineage import run
from test_parcel_lookup import NEAR, parcel


def either_side():
    water = []
    parcels = []
    for index, dx in enumerate((-1 / 256, 0, 1 / 256)):
        east = 500500 + dx
        north = 3300000 + 1100 * index
        water.append([500000, north])
        parcels.append(
            [
                [
                    [east, north],
                    [east + 100, north],
                    [east + 100, north + 100],
                    [east, north + 100],
                    [east, north],
                ]
            ]
        )
    return [layer("水源", "Point", water), layer("地块", "Polygon", parcels)]


def test_K01_04_K07_06_K18_03_equal_and_nearly_equal_distances(tmp_path):
    path = tmp_path / "临界距离.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    first = run(app, key, NEAR, either_side())["current"]
    assert first["count"] == 2
    assert [r["distance"] for r in first["rows"]] == [499.99609375, 500]
    assert [obj["hit"] for obj in first["parcels"]] == [True, True, False]
    other = run(app, key, "改成800米")["current"]
    assert other["count"] == 3 and other["rows"][:2] == first["rows"]
    copied = Service(Project(shutil.copytree(path, tmp_path / "历史复查.smartapp")))
    for label, distance in enumerate([499.99609375, 500, 500.00390625]):
        entry = run(copied, key, f"地块{label}离水源多远")["entries"][-1]
        assert f"最近距离为 {distance} 米" in entry["answer"]
        assert entry["parcelLookup"]["row"]["distance"] == distance
        assert entry["parcelLookup"]["referenceFeature"] == label + 1
        original = parcel(copied, key, version=1, parcel_id=str(label), measurement="distance")
        assert original.result["hit"] == (label != 2)
        assert ("row" in original.result) == (label != 2)
    historical = run(copied, key, "第1版的地块0离水源多远")
    assert historical["current"] == other
    assert "499.99609375 米" in historical["entries"][-1]["answer"]
    assert run(copied, key, "撤销")["current"] == first
    assert run(copied, key, "重做")["current"] == other
    assert run(copied, key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 2
    assert len(app.db.read(key)["entries"]) == 2
