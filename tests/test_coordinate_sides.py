"""Reflection across a zero axis changes sign, independently of display precision."""

import shutil

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_csv_points import table
from test_lineage import run


def near_zero(axis="east"):
    rows = ["点号,经度,纬度,EPSG"]
    for name, offset in [("A", "-0.0000000001"), ("B", "0"), ("C", "0.0000000001")]:
        lon, lat = (offset, "51") if axis == "east" else ("114", offset)
        rows.append(f"{name},{lon},{lat},4326")
    return [table("\n".join(rows))]


@pytest.mark.parametrize("axis", ["east", "north"])
def test_K01_04_K07_06_K18_03_axes_survive_copy_undo_and_redo(tmp_path, axis):
    path = tmp_path / "零度线.smartapp"
    service = Service(Project(path))
    key = service.db.create()
    first = run(service, key, "转成 Web 墨卡托", near_zero(axis))["current"]
    second = run(service, key, "转回 WGS84 经纬度")["current"]
    copy = Service(Project(shutil.copytree(path, tmp_path / "核对坐标.smartapp")))
    for version, data in enumerate((first, second), 1):
        assert data["crs"] == (3857 if version == 1 else 4326)
        rows = data["rows"]
        assert [p["id"] for p in rows] == ["A", "B", "C"]
        left, middle, right = [p[axis] for p in rows]
        assert left < 0 == middle < right
        assert left == -right
        for row in rows:
            state = run(copy, key, f"定位第{version}版的测点{row['id']}")
            assert state["current"] == second
            record = state["entries"][-1]["pointLookup"]
            assert record["point"][axis] == row[axis] and record["version"] == version
            reply = execute(
                "project.points",
                {"version": version, "point_id": row["id"]},
                [],
                workspace=ProjectRef(copy.db.path, key),
            )
            assert reply.outcome == "unchanged" and reply.result == record
    assert run(copy, key, "撤销")["current"] == first
    assert run(copy, key, "重做")["current"] == second
    assert len(service.db.read(key)["entries"]) == 2
