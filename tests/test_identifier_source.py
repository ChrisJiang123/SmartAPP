"""Check the exact feature in the saved dataset, including misses and generated keys."""

import json

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_gis import files
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, parcel


def mixed_keys():
    inputs = files()
    raw = json.loads(inputs[1].content)
    a, b, c = raw["features"]
    a["id"] = " 001 "
    a["properties"] = {"id": "不应显示", "name": "不应显示"}
    del b["id"], c["id"]
    b["properties"] = {"name": "不应显示", "编号": "东区"}
    c["properties"] = None
    inputs[1].content = json.dumps(raw)
    return inputs


@pytest.mark.parametrize("question", [NEAR, BUFFER])
@pytest.mark.parametrize("position", [1, 2])
def test_K03_01_K03_06_K07_06_K07_16_only_the_selected_identifier_source(tmp_path, question, position):
    path = tmp_path / "原始编号.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    items = mixed_keys()
    current = run(app, key, question, items if position == 2 else items[::-1])["current"]
    for number, (label, field) in enumerate(
        [("001", "id"), ("东区", "properties.编号"), ("3", "position")], 1
    ):
        standard = parcel(app, key, parcel_id=label)
        assert not standard.error and "identifierSource" not in standard.result
        answer = parcel(app, key, parcel_id=label, identifier_source=True)
        assert not answer.error and answer.outcome == "unchanged"
        source = {
            "position": position,
            "name": "地块.geojson",
            "feature": number,
            "field": field,
            "trimmed": number == 1,
            "generated": number == 3,
        }
        assert answer.result == standard.result | {"identifierSource": source}
        assert "不应显示" not in str(answer.result)
        assert ("顺序" in "".join(answer.notices)) == (number == 3)
        assert ("空白" in "".join(answer.notices)) == (number == 1)
    assert parcel(app, key, parcel_id="1", identifier_source=True).error == "parcel_missing"
    assert app.db.read(key)["current"] == current and len(app.db.read(key)["entries"]) == 1
    assert describe("project.parcels")["defaults"]["identifier_source"] is False


def test_K03_06_K07_06_K18_02_field_order_survives_cli(tmp_path):
    path = tmp_path / "来源.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    items = mixed_keys()
    raw = json.loads(items[1].content)
    raw["features"][1]["properties"]["id"] = 2
    raw["features"][2]["properties"] = {"name": "  西  站 "}
    items[1].content = json.dumps(raw)
    run(app, key, NEAR, items)
    for name, field, num in [("2", "properties.id", 2), ("西  站", "properties.name", 3)]:
        args = {"identifier_source": True, "parcel_id": name}
        code, out = invoke(
            "project.parcels", "--project", str(path), "--chat", key, "--params", json.dumps(args)
        )
        assert code == 0
        result = out["results"][0]["result"]
        assert result["identifierSource"] == {
            "position": 2,
            "name": "地块.geojson",
            "feature": num,
            "field": field,
            "trimmed": num == 3,
            "generated": False,
        }
        assert not result["hit"] and "row" not in result


@pytest.mark.parametrize(
    "bad",
    [
        {"measurement": "area"},
        {"change_only": True},
        {"site_label": "学校"},
        {"area_unit": "亩"},
        {"identifier_source": 1},
    ],
)
def test_K03_02_K18_03_one_question_at_a_time(bad):
    params = {"identifier_source": True, "parcel_id": "001", **bad}
    assert execute("project.parcels", params, []).error == "params"


def test_K07_06_K11_03_verify_feature_order_even_without_role_metadata():
    from sa_data.parcels import checked_identifier

    items = mixed_keys()
    items[1].name = r"C:\仅本地\宗地.json"
    shapes = [{"id": x} for x in ["001", "东区", "3"]]
    data = {"parcels": shapes}
    assert checked_identifier(items, data, "001")["name"] == "宗地.json"
    for invalid in [
        data | {"parcels": shapes[::-1]},
        data | {"parcelFile": {"position": 1, "name": "宗地.json"}},
    ]:
        with pytest.raises(Issue, match="integrity"):
            checked_identifier(items, invalid, "001")
