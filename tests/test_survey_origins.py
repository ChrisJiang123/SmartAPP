import base64
import json
import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec.models import File, Issue
from sa_tools.project import Project
from test_helmert import points, sample
from test_lineage import run
from test_survey import sample as plane


def test_K05_03_K07_03_exact_survey_answers_after_bad_code_and_restart(tmp_path):
    path = tmp_path / "测绘追溯.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    assert run(app, k, "求平面四参数", [plane(legacy=True)])["pending"]
    assert run(app, k, "EN")["pending"]
    assert run(app, k, "EPSG:4326")["pending"]
    assert run(app, k, "４５４７")["pending"]
    app = Service(Project(path))
    result = run(app, k, "１９８５ 国家高程基准")["current"]
    origins = result["origins"]
    assert origins["epsg"] == {"source": "user", "value": 4547, "quote": "４５４７", "turn": 4}
    assert origins["datum"] == {
        "source": "user",
        "value": "1985 国家高程基准",
        "quote": "１９８５ 国家高程基准",
        "turn": 5,
    }
    assert origins["title"]["source"] == "default"
    assert set(origins) == set(result["query"])
    assert app.db.lineage(k, 1)[0]["sources"][0]["xy_order"] == "EN"
    assert app.db.lineage(k, 1)[0]["origins"] == origins


def test_K05_03_K07_03_spatial_provenance_survives_rejected_convention_and_axis(tmp_path):
    path = tmp_path / "空间.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    lines = points().splitlines()
    lines[0] = "id,role,x,y,z,ref_x,ref_y,ref_z"
    f = File(name="空间.csv", content=base64.b64encode("\n".join(lines).encode()).decode())
    assert run(app, key, "拟合七参数，源 EPSG：４５４７", [f])["pending"]
    assert run(app, key, "参考点投影 EPSG:32650，都是大地高")["pending"]
    assert run(app, key, "不采用位置矢量法")["pending"]
    assert run(app, key, "位置向量法")["entries"][-1]["choiceKind"] == "xy_order"
    app = Service(Project(path))
    out = run(app, key, "EN")["current"]
    records = out["origins"]
    assert records["epsg"] == {"source": "user", "turn": 1, "quote": "源 EPSG：４５４７", "value": 4547}
    assert records["target_epsg"] == {
        "source": "user",
        "turn": 2,
        "quote": "参考点投影 EPSG:32650",
        "value": 32650,
    }
    assert records["datum"] == {"source": "user", "turn": 2, "quote": "大地高", "value": "椭球高"}
    assert records["variant"] == {
        "source": "user",
        "turn": 4,
        "quote": "位置向量法",
        "value": "position_vector",
    }
    assert records["title"]["source"] == "default"
    changed = run(app, key, "标题改成复测")["current"]["origins"]
    assert changed["title"]["turn"] == 6 and changed["title"]["value"] == "复测"
    for field in ("epsg", "target_epsg", "datum", "variant"):
        assert changed[field] == records[field]
    assert app.db.lineage(key, 2)[-1]["origins"] == changed
    assert run(app, key, "撤销")["current"] == out


def test_K05_03_same_crs_both_roles_and_rejected_edit(tmp_path):
    app = Service(Project(tmp_path / "同投影.smartapp"))
    k = app.db.create()
    text = "拟合三维四参数，三平移一尺度，参考 EPSG:4547，源 EPSG:4547，椭球高"
    out = run(app, k, text, [plane()])["current"]
    origins = out["origins"]
    assert origins["epsg"]["quote"] == "源 EPSG:4547"
    assert origins["target_epsg"]["quote"] == "参考 EPSG:4547"
    with sqlite3.connect(app.db.path) as db:
        entries = json.loads(db.execute("SELECT entries FROM chats").fetchone()[0])
        entries[0]["user"] = text.replace("源 EPSG:4547", "")
        db.execute("UPDATE chats SET entries=?", (json.dumps(entries),))
    with pytest.raises(Issue, match="integrity"):
        app.db.lineage(k, 1)


def test_K05_03_legacy_and_new_pending_do_not_mix(tmp_path):
    app = Service(Project(tmp_path / "旧追问.smartapp"))
    k = app.db.create()
    assert run(app, k, "七参数，源 EPSG:4547，参考 EPSG:32650，椭球高", [sample()])["pending"]
    with sqlite3.connect(app.db.path) as db:
        entries = json.loads(db.execute("SELECT entries FROM chats").fetchone()[0])
        entries[0].pop("pendingOrigins")
        db.execute("UPDATE chats SET entries=?", (json.dumps(entries),))
    origins = run(app, k, "位置矢量法")["current"]["origins"]
    assert origins["variant"]["turn"] == 2
    for name in ("epsg", "target_epsg", "datum"):
        assert origins[name]["source"] == "unknown"
    fresh = run(app, k, "求四参数，EPSG:4547，椭球高", [plane()])["current"]["origins"]
    assert fresh["epsg"]["turn"] == 3 and fresh["datum"]["turn"] == 3
    assert "target_epsg" not in fresh


def test_K05_03_input_attributes_have_no_invented_quote(tmp_path):
    app = Service(Project(tmp_path / "原件声明.smartapp"))
    key = app.db.create()
    f = plane().model_copy(update={"source_epsg": 4547, "height_datum": "椭球高"})
    records = run(app, key, "求四参数", [f])["current"]["origins"]
    for name in ("epsg", "datum"):
        assert "quote" not in records[name] and "随附" in records[name]["reason"]
