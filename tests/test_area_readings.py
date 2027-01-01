"""Rectangle dimensions determine the reference areas before any formatting."""

import shutil

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_archive_area_loss import boundary, saved, strip
from test_lineage import run
from test_parcel_lookup import parcel


@pytest.mark.parametrize(
    "start,width,height,covered,remaining",
    [
        (9 + 1 / 262144, 1, 256, 255.9990234375, 0.0009765625),
        (10 - 1 / 262144, 1, 256, 0.0009765625, 255.9990234375),
        (9.25, 1.25, 1.25, 0.9375, 0.625),
        (8, 1.25, 1.25, 1.5625, 0.0),
        (10, 1.25, 1.25, 0.0, 1.5625),
    ],
)
def test_K01_04_K07_06_K11_03_K11_07_K18_03_same_areas_in_detail_and_reopened_project(
    tmp_path, start, width, height, covered, remaining
):
    path = tmp_path / "逐项核对.smartapp"
    app, key, first = saved(path, boundary(strip(start, width, height)))
    raw = {"area": float(width * height), "covered": covered, "remaining": remaining}
    assert {k: first[k] for k in raw} == raw
    assert {k: first["rows"][0][k] for k in raw} == raw
    assert first["zoneArea"] == first["covered"] + first["outside"]
    second = run(app, key, "改成20米")["current"]
    assert second["covered"] == width * height and second["remaining"] == 0
    reader = Service(Project(shutil.copytree(path, tmp_path / "接着看.smartapp")))
    for field, topic in (("area", "整块面积"), ("covered", "覆盖面积"), ("remaining", "未覆盖面积")):
        history = run(reader, key, f"第1版的地块0的{topic}是多少")
        record = history["entries"][-1]
        assert history["current"] == second
        assert record["parcelLookup"]["measurement"] == field
        assert record["parcelLookup"]["row"] == first["rows"][0]
        assert f"{topic}为 {raw[field]} 平方米" in record["answer"]
        detail = parcel(reader, key, parcel_id="0", version=1, measurement=field)
        assert detail.result["row"][field] == raw[field]
    assert run(reader, key, "撤销")["current"] == first
    assert run(reader, key, "重做")["current"] == second
    assert len(app.db.read(key)["entries"]) == 2
