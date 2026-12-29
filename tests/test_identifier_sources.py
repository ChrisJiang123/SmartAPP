"""Keep identifier origin and conflict positions without copying private cells."""

import json

import pytest
from sa_tools.registry import execute
from test_change import pair
from test_gis import Q, files
from test_zonal import PARAMS, parcels


def relocate(file, sources):
    doc = json.loads(file.content)
    for row, source in zip(doc["features"], sources, strict=True):
        value = row.pop("id")
        if source == "id":
            row["id"] = value
        elif source:
            row["properties"][source] = value
        if source and source != "name":
            row["properties"]["name"] = "不应当成编号"
    file.content = json.dumps(doc)
    return file


@pytest.mark.parametrize("route", ["data.parcel_check", "data.check"])
def test_K18_03_K01_03_record_field_counts_with_priority(route):
    file = relocate(files()[1], ["id", "编号", "name"])
    doc = json.loads(file.content)
    doc["features"][0]["properties"]["id"] = None
    file.content = json.dumps(doc)
    original = file.content
    report = execute(route, {}, [file])
    assert not report.error
    # General inspection must still flag the sparse columns and explicit null in this input.
    assert report.result["issues"] == (["fields", "nulls"] if route == "data.check" else [])
    layer = report.result["layers"][0]
    assert layer["identifierSources"] == {"id": 1, "properties.编号": 1, "properties.name": 1}
    assert "不应当成编号" not in str(report)
    assert any("编号" in note and "name" in note and "1 个" in note for note in report.notices)
    assert file.content == original


@pytest.mark.parametrize("generated", [1, 2])
def test_K18_03_K01_03_keep_generated_collision_evidence(generated):
    layer = relocate(files()[1], [None, None, None])
    doc = json.loads(layer.content)
    doc["features"][2 - generated]["properties"]["id"] = " " + str(generated) + " "
    layer.content = json.dumps(doc)
    report = execute("data.check", {}, [layer]).result["layers"][0]
    assert report["identifierSources"] == {"properties.id": 1, "position": 2}
    assert report["identifierConflict"] == {
        "order": "features",
        "position": 1,
        "related_position": 2,
        "default_position": generated,
    }


def test_K18_03_K01_03_empty_metadata_is_not_a_default_identifier():
    point, file = files()
    report = execute("data.check", {}, [file])
    assert report.result["layers"][0]["identifierSources"] == {"id": 3}
    assert "identifierConflict" not in report.result["layers"][0]
    doc = json.loads(file.content)
    for i in (0, 2):
        doc["features"][i]["id"] = "私人内容"
    file.content = json.dumps(doc)
    repeated = execute("data.check", {}, [file])
    assert repeated.result["layers"][0]["identifierConflict"] == {
        "order": "features",
        "position": 1,
        "related_position": 3,
    }
    assert "私人内容" not in str(repeated)
    assert execute("gis.buffer", Q, [point, file]).error == "duplicate"


@pytest.mark.parametrize("route", ["gis.near", "gis.buffer", "rs.zonal"])
@pytest.mark.parametrize("field", ["编号", "name"])
def test_K18_03_K01_03_calculations_disclose_secondary_identifier_field(route, field):
    point, layer = files()
    inputs = [point, relocate(layer, [field] * 3)]
    params = Q
    if route == "rs.zonal":
        inputs = [*pair(), relocate(parcels([(0, -20, 40, 0)]), [field])]
        params = PARAMS
    reply = execute(route, params, inputs)
    assert reply.error is None
    assert any("properties." + field in note for note in reply.notices)
