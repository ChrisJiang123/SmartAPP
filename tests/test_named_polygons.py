"""A named facility outline and the parcels outside it share a plane, not an area."""

from copy import deepcopy

import pytest
from sa_agent.work import Service
from sa_data.parcels import checked_reference
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_buffer_guide import layers
from test_gis import Q
from test_lineage import run
from test_parcel_lookup import parcel
from test_polygon_roles import polygon_files


@pytest.mark.parametrize("command", ["gis.near", "gis.buffer"])
@pytest.mark.parametrize("site", ["学校", "医院", "公园", "道路", "消防站"])
def test_K03_06_K07_06_K18_03_explicit_target_and_parcels_in_either_order(command, site):
    for name in ("东部地块", "北区宗地", "Parcels"):
        inputs = polygon_files(site, name)
        for position, source in [(1, inputs), (2, inputs[::-1])]:
            answer = execute(command, Q | {"site_label": site}, source)
            assert not answer.error
            result = answer.result
            assert result["count"] == 2 and [r["distance"] for r in result["rows"]] == [200, 400]
            assert result["referenceFile"] == {"position": position, "name": site + ".geojson"}
            assert result["parcelFile"] == {"position": 3 - position, "name": name + ".geojson"}
            assert any(
                name + ".geojson" in line and site + ".geojson" in line for line in answer.notices
            )
            assert checked_reference(source, result) == (result["referenceFile"], {site})
            wrong = deepcopy(result)
            wrong["referenceFile"] = wrong["parcelFile"]
            with pytest.raises(Issue, match="integrity"):
                checked_reference(source, wrong)


@pytest.mark.parametrize(
    "first,second",
    [
        ("学校", "医院"),
        ("地块", "宗地"),
        ("学校", "学校"),
        ("学校公园", "地块"),
        ("点位", "地块"),
        ("学校", "区域"),
        ("学校", "水源区地块"),
    ],
)
def test_K07_03_roles_stay_unresolved_with_insufficient_or_conflicting_evidence(first, second):
    sources = polygon_files(first, second)
    for inputs in (sources, sources[::-1]):
        for command in ("gis.near", "gis.buffer"):
            error = execute(command, Q | {"site_label": "学校"}, inputs)
            assert error.error == "roles" and not error.result


def test_K07_03_K07_06_never_reassign_a_legacy_query_from_a_title(tmp_path):
    inputs = polygon_files("学校", "地块")
    assert execute("gis.near", Q | {"title": "学校周边地块"}, inputs).error == "roles"
    app = Service(Project(tmp_path / "学校边界.smartapp"))
    key = app.db.create()
    state = run(app, key, "离学校500米以内的地块有哪些", inputs)
    first = state["current"]
    assert first["count"] == 2 and first["area"] == 20000
    answer = state["entries"][-1]["answer"]
    assert "学校.geojson" in answer and "地块.geojson" in answer
    measured = parcel(app, key, parcel_id="0", measurement="distance", site_label="学校")
    report = measured.result
    assert report["version"] == 1 and report["row"]["distance"] == 200
    assert report["segment"]["reference"]["east"] == 500100
    assert report["segment"]["parcel"]["east"] == 500300
    assert run(app, key, "改成300米")["current"]["count"] == 1
    assert run(app, key, "撤销")["current"] == first


def test_K03_06_K07_06_guide_identifies_the_facility_polygon():
    school = layers(lon=114.31)[1]
    school.name = "学校.geojson"
    region = layers(lon=114.32)[1]
    for data in ([school, region], [region, school]):
        answer = execute("gis.buffer_projection", {"source": 4490, "radius": 100}, data)
        assert not answer.error and answer.outcome == "unchanged"
        assert answer.result["sites"] == [114.31, 30.54, 114.31 + 0.001, 30.54 + 0.001]
        assert answer.result["candidate"]["epsg"] == 4547
        assert any("学校.geojson" in note and "地块.geojson" in note for note in answer.notices)
