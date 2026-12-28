import json
import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_spec.provenance import resolved_params, verify_origins
from sa_tools.project import Project
from test_buffer_guide import layers
from test_declared_buffer import school
from test_gis import files
from test_lineage import run


def proof(state):
    result = state["current"]
    assert result is not None, state["entries"][-1]["answer"]
    records = result["origins"]
    verify_origins(records, resolved_params(result), state["entries"])
    assert "unknown" not in {v["source"] for v in records.values()}
    return records


def test_K05_03_K07_03_select_and_revise(tmp_path):
    svc = Service(Project(tmp_path / "条件.smartapp"))
    k = svc.db.create()
    one = proof(run(svc, k, "用示例数据试试"))
    assert one["radius"]["source"] == "default" and one["radius"]["value"] == 500
    assert one["side"]["source"] == "default"
    assert one["calculationCrs"]["source"] == "inferred"
    east = proof(run(svc, k, "只算东侧的地块"))
    assert east["side"]["quote"] == "东侧" and east["radius"] == one["radius"]
    changed = proof(run(svc, k, "改成０．８ 公里"))
    assert changed["radius"] == {"quote": "０．８ 公里", "turn": 3, "value": 800, "source": "user"}
    assert changed["side"] == east["side"]
    assert proof(run(svc, k, "撤回")) == east
    assert proof(run(svc, k, "重做")) == changed
    run(svc, k, "撤回")
    renamed = proof(run(svc, k, "把标题改成供水范围"))
    assert renamed["title"]["turn"] == 7 and renamed["radius"] == one["radius"]
    history = run(svc, k, "查看来源")["entries"][-1]["lineage"]
    assert [v["version"] for v in history] == [1, 2, 4]
    assert [v["origins"] for v in history] == [one, east, renamed]
    fresh = proof(run(svc, k, "水源附近半公里的地块", files()))
    assert fresh["radius"]["quote"] == "半公里" and fresh["side"]["value"] == "all"
    assert fresh["title"]["source"] == "default"
    switched = proof(run(svc, k, "做缓冲区"))
    assert switched["radius"] == fresh["radius"] and switched["export_uncovered"]["value"] is False


def test_K07_03_K02_02_no_attribution_to_advice_or_invalid_reply(tmp_path):
    path = tmp_path / "投影.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    first = run(app, k, "学校周边１００米缓冲，源 ＥＰＳＧ：４４９０", layers())
    ask = first["entries"][-1]
    assert "epsg" not in ask["pendingOrigins"] and "4547" in ask["options"][0]
    app = Service(Project(path))
    assert run(app, k, "EPSG:4490")["pending"]
    records = proof(run(app, k, ask["options"][0]))
    assert records["source"]["quote"] == "源 ＥＰＳＧ：４４９０" and records["source"]["turn"] == 1
    assert records["epsg"]["quote"] == "计算投影 EPSG:4547" and records["epsg"]["turn"] == 3
    assert records["radius"]["quote"] == "１００米" and records["site_label"]["quote"] == "学校"
    assert records["unit"]["source"] == "default"
    altered = proof(run(app, k, "面积改成平方千米"))
    assert altered["area_unit"]["quote"] == "平方千米" and altered["area_unit"]["value"] == "平方公里"
    assert altered["epsg"] == records["epsg"]
    last = proof(run(app, k, "导出未覆盖面"))
    assert last["export_uncovered"]["quote"] == "导出未覆盖面"
    assert last["area_unit"] == altered["area_unit"]
    result = run(app, k, "标题改成学校缓冲")
    assert proof(result)["epsg"] == records["epsg"]
    assert None not in result["current"]["query"].values()


@pytest.mark.parametrize(("role", "missing"), [("源", "epsg"), ("计算投影", "source")])
def test_K07_03_identical_codes_have_independent_evidence(tmp_path, role, missing):
    app = Service(Project(tmp_path / "双角色.smartapp"))
    key = app.db.create()
    assert run(app, key, f"学校周围15米或25米缓冲，{role} EPSG:4547", school())["pending"]
    assert run(app, key, "EPSG:4547")["pending"]
    records = proof(run(app, key, "25米"))
    assert records[missing]["turn"] == 2 and records[missing]["quote"] == "EPSG:4547"
    assert records["source" if missing == "epsg" else "epsg"]["turn"] == 1
    assert records["radius"]["turn"] == 3


def test_K07_03_shared_and_exact_quotes(tmp_path):
    app = Service(Project(tmp_path / "共用.smartapp"))
    key = app.db.create()
    result = run(app, key, "学校附近半公里缓冲，按 EPSG:4547，面积按公顷显示", school())
    records = proof(result)
    for key_name in ("source", "epsg", "shared_crs"):
        assert records[key_name]["quote"] == "按 EPSG:4547"
    assert records["area_unit"]["quote"] == "公顷"
    for invalid in ("不要导出未覆盖面", "源EPSG:4490，计算EPSG:4547，目标EPSG:4546，学校周围50米缓冲"):
        assert run(app, key, invalid)["current"] == result["current"]
    assert proof(run(app, key, "半径改成1万米"))["radius"]["quote"] == "1万米"


def test_K07_03_legacy_revision_does_not_invent_defaults(tmp_path):
    app = Service(Project(tmp_path / "旧版.smartapp"))
    k = app.db.create()
    run(app, k, "水源附近500米的全部地块", files())
    run(app, k, "标题改成水源范围")
    with sqlite3.connect(app.db.path) as db:
        db.execute("UPDATE versions SET result=json_remove(result, '$.origins')")
    result = run(app, k, "改成半公里")["current"]
    assert result["origins"]["radius"]["quote"] == "半公里"
    assert result["origins"]["side"]["source"] == "unknown"
    assert result["origins"]["title"]["source"] == "unknown"


def test_K05_03_tampering_rejected(tmp_path):
    app = Service(Project(tmp_path / "半径.smartapp"))
    key = app.db.create()
    run(app, key, "水源附近500米的地块", files())
    with sqlite3.connect(app.db.path) as db:
        saved = json.loads(db.execute("SELECT result FROM versions").fetchone()[0])
        saved["origins"]["radius"]["quote"] = "三公里"
        db.execute("UPDATE versions SET result=?", (json.dumps(saved),))
    with pytest.raises(Issue, match="integrity"):
        app.db.lineage(key, 1)
