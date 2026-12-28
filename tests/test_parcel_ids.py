"""Keep missing, explicit null and repeated IDs distinguishable without exposing values."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import pair
from test_gis import Q, files
from test_lineage import run
from test_zonal import PARAMS, parcels


def without_ids(file):
    data = json.loads(file.content)
    for item in data["features"]:
        item.pop("id")
    return data


def numbered():
    point, parcel = files()
    source = without_ids(parcel)
    parcel.content = json.dumps(source)
    return [point, parcel]


@pytest.mark.parametrize("field", ["id", "properties.id", "properties.编号"])
def test_K01_03_explicit_null_never_falls_back_to_label_or_position(field):
    point, parcel = numbered()
    doc = json.loads(parcel.content)
    item = doc["features"][1]
    item["properties"]["name"] = "不回显原值"
    if field == "id":
        item["properties"]["id"] = "不回显原值"
        item["id"] = None
    else:
        item["properties"][field.split(".")[1]] = None
    parcel.content = json.dumps(doc)
    for route in ("gis.near", "gis.buffer"):
        report = execute(route, Q, [point, parcel])
        assert report.error == "feature_id" and not report.result
        assert "第 2 个" in report.notices[0] and "不回显原值" not in str(report)
    assert execute("data.check", {}, [parcel]).result["issues"] == ["feature_id"]


def test_K01_03_K18_03_generated_positions_disclosed_and_never_saved_into_raw(tmp_path):
    point, parcel = numbered()
    raw = parcel.content
    preview = execute("data.summary", {}, [parcel]).result
    assert "3 个" in preview["summary"] and "顺序" in preview["summary"]
    assert not preview["issues"]
    app = Service(Project(tmp_path / "临时编号.smartapp"))
    key = app.db.create()
    result = run(app, key, "水源附近800米缓冲", [point, parcel])["current"]
    assert [row["id"] for row in result["rows"]] == ["1", "2", "3"]
    assert any("顺序" in text and "3 个" in text for text in result["notices"])
    assert app.db.files(result["dataset"])[0][1].content == parcel.content == raw


@pytest.mark.parametrize("generated", [1, 2])
def test_K01_03_conflicting_position_and_real_id_are_both_located(generated):
    point, parcel = numbered()
    doc = json.loads(parcel.content)
    doc["features"][2 - generated]["properties"]["id"] = str(generated)
    parcel.content = json.dumps(doc)
    report = execute("gis.buffer", Q, [point, parcel])
    assert report.error == "duplicate" and report.outcome == "projectUnchanged"
    detail = report.notices[0]
    assert (
        "第 1 个" in detail and "第 2 个" in detail and f"第 {generated} 个要素使用了顺序编号" in detail
    )
    checked = execute("data.check", {}, [parcel]).result
    assert checked["layers"][0]["detail"] == detail and "duplicate" in checked["issues"]


def test_K18_03_zonal_requires_stable_identifier():
    vector = parcels([(0, -20, 40, 0)])
    raw = without_ids(vector)
    vector.content = json.dumps(raw)
    report = execute("rs.zonal", PARAMS, [*pair(), vector])
    assert report.error == "zonal_id" and "第 1 个" in report.notices[0] and not report.result
    raw["features"][0]["properties"]["编号"] = "001"
    vector.content = json.dumps(raw)
    valid = execute("rs.zonal", PARAMS, [*pair(), vector])
    assert valid.result["zonal"]["rows"][0]["id"] == "001"


def test_K01_03_trimmed_duplicate_details_reveal_positions_only():
    point, parcel = numbered()
    obj = json.loads(parcel.content)
    obj["features"][0]["id"] = " 不能回显 "
    obj["features"][2]["id"] = "不能回显"
    parcel.content = json.dumps(obj)
    report = execute("gis.near", Q, [point, parcel])
    assert report.error == "duplicate" and "不能回显" not in str(report)
    assert "第 1 个" in report.notices[0] and "第 3 个" in report.notices[0]
