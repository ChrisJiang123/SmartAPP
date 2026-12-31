"""Selected distances follow the requested snapshot without moving the active version."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_parcel_lookup import BUFFER, mapped
from test_parcel_segment import segment


def test_K01_04_K07_06_K11_03_distance_reopen_and_redo(tmp_path):
    folder = tmp_path / "距离项目.smartapp"
    app, key, first = mapped(folder)
    second = run(app, key, "改成800米")["current"]
    expected = segment(500700, 3300000, 500000, 3300000)
    found = run(app, key, "地块1离水源多远")["entries"][-1]["parcelLookup"]
    assert found["segment"] == expected and found["version"] == 2
    copied = shutil.copytree(folder, tmp_path / "复核距离.smartapp")
    reopened = Service(Project(copied))
    saved = reopened.db.read(key, review=True)
    assert saved["current"] == second and saved["entries"][-1]["parcelLookup"] == found
    old = run(reopened, key, "第1版地块1的距离是多少")
    assert old["current"] == second and "segment" not in old["entries"][-1]["parcelLookup"]
    assert run(reopened, key, "撤销")["current"] == first
    later = run(reopened, key, "第2版的地块1离水源多远")
    assert later["current"] == first and later["entries"][-1]["parcelLookup"] == found
    assert run(reopened, key, "重做")["current"] == second
    assert run(reopened, key, "地块1的距离是多少")["entries"][-1]["parcelLookup"]["segment"] == expected
    assert app.db.read(key)["entries"] == saved["entries"]


def test_K07_06_K11_03_reference_end_is_not_the_edge_of_buffer(tmp_path):
    app, key, first = mapped(tmp_path / "范围边界.smartapp", BUFFER)
    second = run(app, key, "改成400米")["current"]
    for version in [1, 2]:
        found = run(app, key, f"第{version}版地块0的距离是多少")
        assert found["current"] == second
        lookup = found["entries"][-1]["parcelLookup"]
        assert lookup["version"] == version
        assert lookup["row"]["covered"] == (10000 if version == 1 else 0)
        assert lookup["segment"] == segment(500500, 3300000, 500000, 3300000)
    assert run(app, key, "撤销")["current"] == first
