"""Check older CRS declarations independently from the map and lookup widgets."""

import json
from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_command_phrases import UTTERANCES
from test_lineage import run
from test_peak_lookup import lookup
from test_project_audit import check
from test_six_degree import points


def legacy(path, command, change=None):
    app = Service(Project(path))
    key = app.db.create()
    if command == "six":
        data = run(app, key, "把点表换带到2000六度带117度，加带号", points(4490, 117))["current"]
    else:
        make, words = UTTERANCES[command]
        data = run(app, key, words[0], make())["current"]
    assert data and data["analysis"] == "projection"
    with closing(app.db.connect()) as db, db:
        db.execute("UPDATE chats SET entries=json_remove(entries,'$[0].resultStamp') WHERE id=?", (key,))
        if change:
            record = json.loads(
                db.execute("SELECT result FROM versions WHERE chat=?", (key,)).fetchone()[0]
            )
            change(record)
            db.execute("UPDATE versions SET result=? WHERE chat=?", (json.dumps(record), key))
    return app, key, data


@pytest.mark.parametrize(
    "command,change",
    [
        ("crs.project", lambda d: d.update(crs=4548)),
        ("crs.project", lambda d: d["query"].update(prefix=True)),
        ("crs.project", lambda d: d["query"].update(meridian=117)),
        ("crs.project", lambda d: d["query"].update(target=4547)),
        ("six", lambda d: d["query"].pop("width")),
        ("six", lambda d: d.update(sourceCrs=4326)),
        ("crs.geographic", lambda d: d.update(crs=4326)),
        ("crs.utm", lambda d: d.update(crs=32651)),
        ("crs.utm", lambda d: d.update(sourceCrs=4490)),
        ("crs.web", lambda d: d["query"].update(target=4326)),
        ("crs.web", lambda d: d.update(customWkt="other")),
        ("crs.custom", lambda d: d.update(crs=4547)),
        ("crs.custom", lambda d: d.pop("customWkt")),
        ("crs.custom", lambda d: d.update(customWkt="unreadable")),
        ("crs.custom", lambda d: d["query"].update(false_east=d["query"]["false_east"] + 10)),
    ],
)
def test_K01_05_K02_02_K18_03_reject_contradictory_projection_declarations(tmp_path, command, change):
    app, key, first = legacy(tmp_path / "投影声明.smartapp", command, change)
    assert app.state(key, strict_result=True)["current"].get("unavailable")
    assert check(app, key).error == "integrity"
    assert lookup(app, key, point_id=first["rows"][0]["id"]).error == "integrity"


@pytest.mark.parametrize(
    "command", ["crs.project", "six", "crs.geographic", "crs.custom", "crs.utm", "crs.web"]
)
def test_K01_05_K02_02_K18_03_previous_projection_families_still_open(tmp_path, command):
    app, key, first = legacy(tmp_path / "投影原表.smartapp", command)
    assert app.state(key, strict_result=True)["current"] == first
    assert not check(app, key).error
    assert lookup(app, key, point_id=first["rows"][0]["id"]).result["crs"] == first["crs"]
