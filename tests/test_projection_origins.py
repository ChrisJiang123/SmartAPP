import json
import sqlite3

import pytest
from sa_agent.intent import parse
from sa_agent.projection_origins import projection_origins
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_crs_phrases import EXAMPLES
from test_csv_points import table
from test_lineage import run
from test_projection import points


def test_K05_03_K02_01_all_registered_projection_phrases():
    for phrase, _expected in EXAMPLES:
        plan = parse(phrase, None, True)
        records = projection_origins(
            plan.query, [phrase], {}, None, [{"user": phrase}], [], retrying=False
        )
        assert set(records) == set(plan.query)
        for k, origin in records.items():
            assert origin["value"] == plan.query[k]
            if origin["source"] == "default":
                assert k == "title" or (k == "prefix" and origin["value"] is False)
            else:
                assert origin["source"] == "user" and origin["quote"] in phrase


def test_K05_03_K02_01_projection_code_and_adjustment_history(tmp_path):
    app = Service(Project(tmp_path / "点.smartapp"))
    k = app.db.create()
    v1 = run(app, k, "请帮我转为 EPSG：４５２６", points())["current"]
    orig = v1["origins"]
    for key, value in [("meridian", 114), ("prefix", True)]:
        assert orig[key] == {"value": value, "quote": "EPSG：４５２６", "source": "user", "turn": 1}
    assert orig["sourceCrs"]["source"] == "inferred" and orig["sourceCrs"]["value"] == 4490
    assert orig["title"]["source"] == "default"
    v2 = run(app, k, "去掉带号")["current"]
    assert v2["origins"]["meridian"] == orig["meridian"]
    assert v2["origins"]["prefix"] == {"value": False, "source": "user", "quote": "去掉带号", "turn": 2}
    rename = run(app, k, "把标题改成东区")["current"]
    assert rename["origins"]["title"]["turn"] == 3
    assert rename["origins"]["sourceCrs"] == orig["sourceCrs"]
    assert run(app, k, "撤销")["current"] == v2
    v4 = run(app, k, "三度带一百一十四度")["current"]
    assert v4["origins"]["prefix"]["source"] == "default"
    assert v4["origins"]["meridian"]["quote"] == "一百一十四度"
    assert [i["version"] for i in app.db.lineage(k, 4)] == [1, 2, 4]


def test_K05_03_K07_03_csv_axis_source_and_suggestion_are_distinct(tmp_path):
    path = tmp_path / "接续.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    f = table("id,x,y\n1,114,30\n")
    assert run(app, k, "转成2000三度带，加带号", [f])["entries"][-1]["choiceKind"] == "xy_order"
    assert run(app, k, "EN")["entries"][-1]["choiceKind"] == "source_epsg"
    assert run(app, k, "EPSG:999999")["pending"]
    app = Service(Project(path))
    ask = run(app, k, "EPSG： 4490")["entries"][-1]
    assert ask["askMeridian"]
    assert run(app, k, "115度")["pending"]
    out = run(app, k, "第三十八带")["current"]
    assert out["crs"] == 4526
    data = out["origins"]
    assert data["meridian"] == {"source": "user", "turn": 6, "value": 114, "quote": "第三十八带"}
    assert data["sourceCrs"] == {"source": "user", "turn": 4, "value": 4490, "quote": "EPSG： 4490"}
    assert data["prefix"] == {"source": "user", "turn": 1, "value": True, "quote": "加带号"}
    geo = run(app, k, "转回经纬度")["current"]["origins"]
    assert geo["sourceCrs"] == data["sourceCrs"]
    assert geo["target"]["turn"] == 7 and geo["target"]["value"] == 4490
    assert app.db.lineage(k, 2)[-1]["origins"] == geo


def test_K05_03_K02_03_new_source_and_web_target(tmp_path):
    app = Service(Project(tmp_path / "网页.smartapp"))
    k = app.db.create()
    f = table("id,经度,纬度\na,114,30")
    assert run(app, k, "转成 Web 墨卡托", [f])["pending"]
    source = run(app, k, "4326")["current"]["origins"]
    assert source["target"]["turn"] == 1 and source["target"]["value"] == 3857
    assert source["sourceCrs"]["turn"] == 2
    wgs = run(app, k, "转回经纬度")["current"]["origins"]
    assert wgs["target"]["turn"] == 3 and wgs["target"]["value"] == 4326
    v3 = run(app, k, "转换为经纬度", points())["current"]["origins"]
    assert v3["sourceCrs"]["source"] == "inferred" and v3["target"]["value"] == 4490


def test_K05_03_projection_trace_rejects_wrong_source_code(tmp_path):
    app = Service(Project(tmp_path / "篡改.smartapp"))
    k = app.db.create()
    run(app, k, "三度带114度", points())
    with sqlite3.connect(app.db.path) as db:
        v = json.loads(db.execute("SELECT result FROM versions").fetchone()[0])
        v["sourceCrs"] = 4326
        db.execute("UPDATE versions SET result=?", (json.dumps(v),))
    with pytest.raises(Issue, match="integrity"):
        app.db.lineage(k, 1)
