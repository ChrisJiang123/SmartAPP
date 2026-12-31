"""The reference of a distance is a particular input, independent of title and folder."""

import pytest
from sa_agent.work import Service
from sa_data.parcels import checked_reference
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import Q, files
from test_lineage import run
from test_parcel_lookup import NEAR, parcel


@pytest.mark.parametrize("command", ["gis.near", "gis.buffer"])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("name", ["学校.geojson", "同名.geojson", "村  东.geojson"])
def test_K03_01_K07_03_K07_06_record_the_reference_input(command, reverse, name):
    source = files()
    source[0].name = name
    source[1].name = "同名.geojson"
    original = [item.model_dump() for item in source]
    answer = execute(command, Q, source[::-1] if reverse else source)
    assert not answer.error and answer.result["rows"][0]["distance"] == 500
    assert answer.result["referenceFile"] == {"position": 2 if reverse else 1, "name": name}
    # Preserve the original full command payload, including buffer defaults.
    defaults = {"shared_crs": False, "export_uncovered": False} if command == "gis.buffer" else {}
    assert answer.result["query"] == Q | defaults
    assert [item.model_dump() for item in source] == original


@pytest.mark.parametrize("folder", ["E:\\医院\\", "/水源/", "../医院/"])
def test_K03_02_K07_03_directory_names_do_not_identify_the_point_layer(folder):
    source = files()
    source[0].name = folder + "学校.geojson"
    answer = execute("gis.near", Q | {"site_label": "学校"}, source)
    assert not answer.error and answer.result["referenceFile"] == {"name": "学校.geojson", "position": 1}
    review = execute("gis.near", Q, source)
    assert not review.error and review.result["referenceReview"] == "学校.geojson"
    assert folder not in "".join(review.notices)


def test_K03_06_K07_06_K18_03_query_receives_only_the_saved_reference(tmp_path):
    app = Service(Project(tmp_path / "来源.smartapp"))
    key = app.db.create()
    source = files()
    source[0].name = "点位.geojson"
    source[1].name = "水源区地块.geojson"
    state = run(app, key, NEAR, source[::-1])
    ref = {"position": 2, "name": "点位.geojson"}
    first = state["current"]
    assert first["referenceFile"] == ref and first["referenceReview"] == ref["name"]
    assert "水源" not in first["query"]["title"]
    assert "核对" in state["entries"][-1]["answer"]
    assert (
        parcel(app, key, parcel_id="0", measurement="distance", site_label="水源").error == "parcel_site"
    )
    measured = parcel(app, key, parcel_id="0", measurement="distance")
    assert measured.result["referenceFile"] == ref and measured.result["row"]["distance"] == 500
    for other in ({"measurement": "area"}, {}):
        assert "referenceFile" not in parcel(app, key, parcel_id="0", **other).result
    assert app.db.read(key)["current"] == first


def test_K03_02_K18_03_legacy_source_and_inconsistent_file_record():
    items = files()
    source = {"name": "水源.geojson", "position": 1}
    assert checked_reference(items, {}) == (source, {"水源"})
    for bad in [
        None,
        source | {"position": True},
        source | {"position": 2},
        source | {"name": "地块.geojson"},
    ]:
        with pytest.raises(Issue, match="integrity"):
            checked_reference(items, {"referenceFile": bad})
