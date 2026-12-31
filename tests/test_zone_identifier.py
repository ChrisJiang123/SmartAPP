"""The table is sorted, the source is not. Some table rows have no map polygon."""

import json

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_change import pair
from test_cli import invoke
from test_lineage import run
from test_parcel_lookup import parcel
from test_zonal import parcels
from test_zonal_gpkg import packaged
from test_zonal_lookup import ENVELOPES, ZONAL_ASK
from test_zonal_shp import shp


@pytest.mark.parametrize("slot", [1, 2, 3])
def test_K01_02_K03_06_K07_06_K18_03_match_original_positions_not_sorted_or_clipped(tmp_path, slot):
    path = tmp_path / "分区来源.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    inputs = list(pair())
    inputs.insert(slot - 1, parcels(ENVELOPES))
    first = run(app, key, ZONAL_ASK, inputs)["current"]
    assert first["version"] == 1
    assert first["zonal"]["rows"][0]["id"] == "0"
    for label, num in [("0", 7), ("4", 3), ("5", 2), ("6", 1)]:
        standard = parcel(app, key, parcel_id=label)
        args = {"parcel_id": label, "identifier_source": True}
        response = parcel(app, key, **args)
        assert not response.error and response.outcome == "unchanged"
        source = {
            "name": "地块.geojson",
            "position": slot,
            "feature": num,
            "field": "id",
            "generated": False,
            "trimmed": False,
        }
        assert response.result == standard.result | {"identifierSource": source}
        assert response.result["mapped"] == (label != "4")
        entry = run(app, key, f"地块{label}的编号来源")["entries"][-1]
        assert entry["parcelLookup"] == response.result
        assert f"第 {slot} 个文件“地块.geojson”的第 {num} 个要素" in entry["answer"]
        assert "GeoJSON" in entry["answer"] and "字段 id" in entry["answer"]
    code, out = invoke(
        "project.parcels", "--project", str(path), "--chat", key, "--params", json.dumps(args)
    )
    assert code == 0 and out["results"][0]["result"] == response.result
    assert parcel(app, key, parcel_id="9", identifier_source=True).error == "parcel_missing"
    assert app.db.read(key)["current"] == first


@pytest.mark.parametrize("gpkg", [True, False])
def test_K01_02_K03_01_K07_06_same_command_for_package_and_shape_table(tmp_path, gpkg):
    app = Service(Project(tmp_path / "其他图层.smartapp"))
    key = app.db.create()
    layers = (
        [
            packaged(parcels(ENVELOPES)).model_copy(
                update={"gpkg_layer": "uncovered", "gpkg_id": "parcel_id"}
            )
        ]
        if gpkg
        else shp()
    )
    before, after = pair()
    first = run(app, key, ZONAL_ASK, [before, *layers, after])["current"]
    assert first["version"] == 1
    label = "5" if gpkg else "东区"
    answer = parcel(app, key, parcel_id=label, identifier_source=True)
    assert not answer.error and answer.result["analysis"] == "change"
    source = answer.result["identifierSource"]
    assert source["feature"] == 2 and source["position"] == 2
    if gpkg:
        assert source["field"] == "parcel_id" and source["layer"] == "uncovered"
    else:
        assert source["field"] == "id" and source["attributes"] == {"name": "界线.dbf", "position": 3}
    assert app.db.read(key)["current"] == first


def test_K07_06_K11_03_never_identify_a_zone_by_the_clipped_layer_or_an_unverified_key(tmp_path):
    from sa_data.parcels import checked_zone_identifier

    inputs = [*pair(), parcels(ENVELOPES)]
    app = Service(Project(tmp_path / "检查行.smartapp"))
    key = app.db.create()
    result = run(app, key, ZONAL_ASK, inputs)["current"]
    assert checked_zone_identifier(inputs, result, "4")["feature"] == 3
    for bad in [
        result | {"sourceCrs": 4490},
        result | {"zonal": result["zonal"] | {"rows": result["zonal"]["rows"][::-1]}},
    ]:
        with pytest.raises(Issue, match="integrity"):
            checked_zone_identifier(inputs, bad, "4")
