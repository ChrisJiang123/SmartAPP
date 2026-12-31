"""GeoPackage has a chosen layer and identifier column, including names like 'position'."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_cli import invoke
from test_gpkg_parcels import inputs
from test_lineage import run
from test_parcel_lookup import BUFFER, parcel

REVERSE = """
ALTER TABLE uncovered ADD COLUMN position TEXT;
UPDATE uncovered SET position=CASE WHEN fid=1 THEN ' 001 ' ELSE '002' END;
UPDATE uncovered SET fid=31 WHERE fid=1;
UPDATE uncovered SET fid=15 WHERE fid=2;
"""


@pytest.mark.parametrize("layer", ["uncovered", None])
@pytest.mark.parametrize(
    "field,label,row,trimmed",
    [
        ("position", "001", 2, True),
        ("position", "002", 1, False),
        ("fid", "15", 1, False),
        ("fid", "31", 2, False),
        ("parcel_id", "001", 2, False),
    ],
)
def test_K01_02_K03_01_K07_06_preserve_the_actual_selected_field(
    tmp_path, layer, field, label, row, trimmed
):
    path = tmp_path / "来源.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    data = inputs(REVERSE, field=field, name=layer)
    original = data[1].content
    current = run(app, key, BUFFER, data)["current"]
    assert current["version"] == 1
    standard = parcel(app, key, parcel_id=label)
    answer = parcel(app, key, parcel_id=label, identifier_source=True)
    assert answer.error is None and answer.outcome == "unchanged"
    source = {
        "name": "地块.gpkg",
        "position": 2,
        "layer": "uncovered",
        "field": field,
        "feature": row,
        "orderBy": "fid",
        "trimmed": trimmed,
        "generated": False,
    }
    assert answer.result == standard.result | {"identifierSource": source}
    assert ("首尾空白" in "".join(answer.notices)) == trimmed
    assert "临时" not in "".join(answer.notices)
    assert app.db.read(key)["current"] == current and len(app.db.read(key)["entries"]) == 1
    assert data[1].content == original
    state = run(app, key, f"地块{label}的编号来源")
    entry = state["entries"][-1]
    assert entry["parcelLookup"]["identifierSource"] == source
    assert f"“uncovered”图层，编号字段为“{field}”" in entry["answer"]
    assert f"按主键“fid”升序排列，它在第 {row} 行" in entry["answer"]
    assert entry["answer"].count("。") <= 3 and state["current"] == current


def test_K03_06_K07_06_K07_16_id_column_is_not_a_geojson_path(tmp_path):
    path = tmp_path / "带点的列.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    data = inputs(
        'ALTER TABLE uncovered RENAME COLUMN parcel_id TO "properties.name";',
        field="properties.name",
        name=None,
    )
    run(app, key, BUFFER, data[::-1])
    args = {"parcel_id": "001", "identifier_source": True}
    code, out = invoke(
        "project.parcels", "--project", str(path), "--chat", key, "--params", json.dumps(args)
    )
    assert code == 0
    source = out["results"][0]["result"]["identifierSource"]
    assert source["layer"] == "uncovered" and source["field"] == "properties.name"
    assert source["position"] == 1 and source["orderBy"] == "fid"
