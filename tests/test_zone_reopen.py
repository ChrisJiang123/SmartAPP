"""Change questions retain the version and clipped coverage of a stored map."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_zonal import parcels
from test_zonal_lookup import ZONAL_ASK, zone_map


def test_K01_04_K07_06_K18_03_restored_changes_do_not_reassign_a_boundary(tmp_path):
    folder = tmp_path / "图内变化.smartapp"
    app, key, first = zone_map(folder)
    second = run(app, key, "阈值改成4")["current"]
    assert second["version"] == 2
    copy = shutil.copytree(folder, tmp_path / "复查变化.smartapp")
    checking = Service(Project(copy))
    # Changes of -5 and +4 occupy adjacent 10 m by 10 m pixels.
    for version, area, count in ((1, 100, 1), (2, 200, 2)):
        read = run(checking, key, f"第{version}版的地块5变化了多少")
        assert read["current"] == second
        lookup = read["entries"][-1]["parcelLookup"]
        assert lookup["version"] == version and lookup["mapped"]
        assert lookup["zone"]["area"] == area and lookup["zone"]["changed"] == count
        shared = run(checking, key, f"第{version}版的地块3变化了多少")
        zone = shared["entries"][-1]["parcelLookup"]["zone"]
        assert zone["status"] == "shared_only" and zone["area"] is None
    assert run(checking, key, "撤销")["current"] == first
    assert run(checking, key, "定位地块5")["entries"][-1]["parcelLookup"]["zone"]["area"] == 100
    assert run(checking, key, "重做")["current"] == second
    assert len(app.db.read(key)["entries"]) == 2


def test_K18_03_K07_06_partial_coverage_is_disclosed_not_extrapolated(tmp_path):
    app = Service(Project(tmp_path / "部分覆盖.smartapp"))
    key = app.db.create()
    # Half the rectangle is outside the image. Its only sampled centre
    # has a +5 change. The area is one changed pixel, not the whole parcel.
    layer = parcels([(-10, -10, 10, 0)])
    first = run(app, key, ZONAL_ASK, [*pair(), layer])["current"]
    (row,) = first["zonal"]["rows"]
    assert row["parcelArea"] == 200 and row["gridArea"] == 100
    entry = run(app, key, "地块0的变化面积是多少")["entries"][-1]
    report = entry["parcelLookup"]
    assert report["mapped"] and report["zone"]["extent"] == "partial"
    assert report["zone"]["area"] == 100
    assert "只覆盖了部分地块" in entry["answer"]
