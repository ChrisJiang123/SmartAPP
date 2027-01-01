"""Never present projected eastings as longitudes in an early project."""

from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_peak_lookup import lookup
from test_project_audit import check
from test_project_points import project_points


def earlier_projection(path, edit, geographic=False):
    app, key, first = project_points(path)
    if geographic:
        first = run(app, key, "转回经纬度")["current"]
    version = first["version"]
    with closing(app.db.connect()) as db, db:
        db.execute(
            "UPDATE chats SET entries=json_remove(entries,?) WHERE id=?",
            (f"$[{version - 1}].resultStamp", key),
        )
        db.execute("UPDATE versions SET result=" + edit + " WHERE chat=? AND num=?", (key, version))
    return app, key, first


@pytest.mark.parametrize(
    "geographic,edit",
    [
        (False, "json_set(result,'$.unit','degree')"),
        (True, "json_set(result,'$.unit','m')"),
        (True, "json_remove(result,'$.unit')"),
        (False, "json_set(result,'$.unit',null)"),
        (False, "json_set(result,'$.crs',4490)"),
        (True, "json_set(result,'$.rows[1].north',91)"),
        (True, "json_set(result,'$.rows[0].east',181)"),
        (False, "json_set(result,'$.rows[1].id','A10')"),
        (False, "json_set(result,'$.rows[1].north',json('false'))"),
        (False, "json_remove(result,'$.rows[0].east')"),
        (False, "json_set(result,'$.count',14)"),
        (False, "json_set(result,'$.roundtripMm',-1)"),
    ],
)
def test_K01_05_K02_02_K07_06_inconsistent_units_and_rows_hidden(tmp_path, geographic, edit):
    app, key, first = earlier_projection(tmp_path / "历史点位.smartapp", edit, geographic)
    state = app.state(key, strict_result=True)
    assert state["current"].get("unavailable") and state["current"]["version"] == first["version"]
    assert check(app, key).error == "integrity"
    assert lookup(app, key, point_id="A10", axis="longitude").error == "integrity"


def test_K01_05_K02_02_K07_06_original_three_degree_table_predates_unit(tmp_path):
    path = tmp_path / "早期三度带.smartapp"
    app, key, first = earlier_projection(path, "json_remove(result,'$.unit','$.query.width')")
    original = app.state(key, strict_result=True)["current"]
    assert original["crs"] == 4547 and original["rows"] == first["rows"]
    assert not check(app, key).error
    assert lookup(app, key, point_id="A10", axis="longitude").error == "point_metre"
    exact = lookup(app, key, point_id="A10", axis="east")
    assert exact.result["coordinate"] == {"axis": "east", "value": 500000}
    assert exact.result["unit"] == "m"
    again = Service(Project(path))
    entry = run(again, key, "测点A10的东坐标是多少米")["entries"][-1]
    assert "500000.0 米" in entry["answer"] and entry["pointLookup"] == exact.result
    with closing(app.db.connect()) as db:
        assert db.execute("SELECT json_type(result,'$.unit') FROM versions").fetchone()[0] is None
