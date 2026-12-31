"""Historical parcel areas stay bound to the question after copying a project."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_parcel_lookup import BUFFER, mapped


def test_K01_04_K07_06_K11_03_parcel_area_units_follow_the_saved_radius(tmp_path):
    folder = tmp_path / "地块面积.smartapp"
    app, key, first = mapped(folder, BUFFER)
    start = run(app, key, "地块0有多少亩")
    assert start["current"] == first and "15 亩" in start["entries"][-1]["answer"]
    second = run(app, key, "改成400米")["current"]
    assert second["version"] == 2
    copy = shutil.copytree(folder, tmp_path / "复查面积.smartapp")
    other = Service(Project(copy))
    assert other.db.read(key)["entries"][1] == start["entries"][-1]
    for prefix, version, covered, display in [("第1版的", 1, 10000, 0.01), ("", 2, 0, 0)]:
        compared = run(other, key, prefix + "地块0的覆盖面积是多少平方公里")
        assert compared["current"] == second
        item = compared["entries"][-1]
        result = item["parcelLookup"]
        assert result["version"] == version and result["row"]["covered"] == covered
        assert result["displayValue"] == result["displayArea"] == display
        assert f"{display} 平方公里" in item["answer"] and f"第 {version} 版" in item["answer"]
    assert run(other, key, "撤销")["current"] == first
    rest = run(other, key, "地块2的未覆盖面积是多少公顷")
    assert "未覆盖面积约为 1 公顷" in rest["entries"][-1]["answer"]
    assert rest["current"] == first
    assert run(other, key, "重做")["current"] == second
    audit = run(Service(Project(copy)), key, "核对本次对话")
    assert audit["current"] == second and "audit" in audit["entries"][-1]
    assert len(app.db.read(key)["entries"]) == 3
