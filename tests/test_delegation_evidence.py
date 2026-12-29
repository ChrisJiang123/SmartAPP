"""A preset radius has a user instruction and a distinct numeric source."""

import copy

import pytest
from sa_agent.work import Service
from sa_spec import zh
from sa_spec.models import Issue
from sa_spec.provenance import verify_origins
from sa_tools.project import Project
from test_buffer_guide import layers
from test_declared_buffer import school
from test_delegated_buffer import AUTHORIZATIONS, GOAL
from test_lineage import run


@pytest.mark.parametrize("phrase", AUTHORIZATIONS + ["缓冲区的半径 ： 由 你 来 定"])
def test_K07_03_K18_03_exact_instruction_and_default_have_separate_evidence(tmp_path, phrase):
    path = tmp_path / "半径.smartapp"
    service = Service(Project(path))
    k = service.db.create()
    statement = f"源 EPSG:4490，{GOAL}， {phrase} ，按亩输出。"
    pending = run(service, k, statement, layers())
    before = pending["entries"][-1]["pendingOrigins"]["radius"]
    assert before["source"] == "default" and before["value"] == 300
    assert "turn" not in before and "quote" not in before
    assert before["delegation"] == {"turn": 1, "quote": phrase}
    service = Service(Project(path))
    done = run(service, k, "计算投影 EPSG:4547")["current"]
    assert done["origins"]["radius"] == before
    assert before["reason"] in done["notices"]
    revise = run(service, k, "改用公顷")["current"]
    assert revise["origins"]["radius"] == before
    explicit = run(service, k, "半径改成 0.3 公里")["current"]
    assert explicit["origins"]["radius"] == {
        "source": "user",
        "value": 300.0,
        "turn": 4,
        "quote": "0.3 公里",
    }
    tree = run(service, k, "查看来源")["entries"][-1]["lineage"]
    assert [v["origins"]["radius"] for v in tree] == [before, before, explicit["origins"]["radius"]]
    assert run(service, k, "撤销")["current"] == revise
    assert run(service, k, "重做")["current"] == explicit
    assert run(service, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 3


@pytest.mark.parametrize("label", [zh.PRESET_OPTION, zh.PRESET_REPLY])
def test_K07_03_delegation_by_reply_quotes_the_selected_message_only(tmp_path, label):
    app = Service(Project(tmp_path / "依据.smartapp"))
    key = app.db.create()
    ask = run(app, key, GOAL + "，你定，按亩显示", school())
    assert not ask["current"]
    preset = run(app, key, label)["current"]
    assert preset["origins"]["radius"]["delegation"] == {"turn": 2, "quote": label}
    assert "delegation" not in run(app, key, "用示例数据试试")["current"]["origins"]["radius"]


@pytest.mark.parametrize(
    "fault",
    ["command", "value", "reason", "missing", "turn", "truncated", "replaced", "number", "extra"],
)
def test_K05_03_K07_03_validate_delegation_against_the_message_and_preset(fault):
    entries = [
        {"user": "半径你定"},
        {"user": "半径改成300米"},
        {"user": "源坐标系你定"},
        {"user": "不是半径你定"},
    ]
    record = {"source": "default", "reason": zh.BUFFER_PRESET, "value": 300.0}
    verify_origins({"radius": record}, {"radius": 300.0}, entries)
    proof = {"turn": 1, "quote": "半径你定"}
    record["delegation"] = proof
    verify_origins({"radius": copy.deepcopy(record)}, {"radius": 300.0}, entries)
    key = "radius"
    if fault == "command":
        key = "area"
    if fault == "value":
        record["value"] = 250.0
    if fault == "reason":
        record["reason"] = zh.DEFAULT_DISTANCE
    if fault == "missing":
        proof.pop("quote")
    if fault == "turn":
        proof["turn"] = 5
    if fault == "truncated":
        proof["quote"] = "你定"
    if fault == "replaced":
        proof.update(turn=3, quote=entries[2]["user"])
    if fault == "number":
        proof.update(turn=2, quote=entries[1]["user"])
    if fault == "extra":
        proof["turn"] = 4
    with pytest.raises(Issue, match="integrity"):
        verify_origins({key: record}, {key: record["value"]}, entries)
