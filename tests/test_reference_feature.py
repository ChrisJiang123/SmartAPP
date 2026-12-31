"""The end of a distance belongs to one original feature, not the entire layer."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import box, layer
from test_lineage import run
from test_lookup_receipt import alter
from test_parcel_lookup import parcel
from test_polygon_roles import polygon_files


@pytest.mark.parametrize("reverse_files", [False, True])
@pytest.mark.parametrize("swap", [False, True])
def test_K03_06_K07_06_K18_03_nearest_feature_is_not_the_file_number(tmp_path, reverse_files, swap):
    source = polygon_files("学校", "地块")
    # Parcel 0 occupies [500300,500400]. The schools end at 500100 and start at 500600.
    close = [box(500000), box(500600)]
    source[0] = layer("学校", "Polygon", [box(502000), *(close[::-1] if swap else close)])
    app = Service(Project(tmp_path / "原始顺序.smartapp"))
    key = app.db.create()
    first = run(app, key, "离学校500米以内的地块有哪些", source[::-1] if reverse_files else source)
    assert first["current"]["count"] == 2
    report = parcel(app, key, parcel_id="0", measurement="distance", site_label="学校")
    assert report.result["referenceFile"]["position"] == (2 if reverse_files else 1)
    assert report.result["referenceFeature"] == 2
    assert report.result["segment"]["ties"] == 2
    assert report.result["segment"]["reference"]["east"] == (500600 if swap else 500100)
    assert report.result["row"]["distance"] == 200
    assert "referenceFeature" not in parcel(app, key, parcel_id="0", measurement="area").result
    answer = run(app, key, "地块0离学校多远")["entries"][-1]
    assert answer["parcelLookup"] == report.result
    assert "第 2 个地物" in answer["answer"] and "并列" in answer["answer"]
    alter(app, key, lambda entry: entry["parcelLookup"].update(referenceFeature=1))
    view = app.state(key, strict_result=True)
    assert view["current"] == first["current"]
    assert "重新询问" in view["entries"][-1]["answer"] and "parcelLookup" not in view["entries"][-1]


def test_K03_02_K07_06_intersection_and_missing_record(tmp_path):
    source = polygon_files("学校", "地块")
    source[0] = layer("学校", "Polygon", [box(502000), box(500300)])
    app = Service(Project(tmp_path / "相交.smartapp"))
    key = app.db.create()
    run(app, key, "离学校50米以内的地块有哪些", source)
    hit = parcel(app, key, parcel_id="0", measurement="distance").result
    assert hit["referenceFeature"] == 2 and hit["row"]["distance"] == 0
    absent = parcel(app, key, parcel_id="1", measurement="distance").result
    assert not absent["hit"] and "referenceFeature" not in absent and "segment" not in absent
