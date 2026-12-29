"""Replay radius and display unit revisions without mixing their evidence."""

from __future__ import annotations

import csv
import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from sa_agent.intent import parse
from sa_server.api import create_app
from sa_spec.models import Issue
from test_declared_buffer import school
from test_lineage import run

SAME = [
    ("面积按亩显示", "请把刚才的面积单位改为亩", "亩", "亩"),
    ("按公顷显示", "面积用 HA 显示", "公顷", "HA"),
    ("按公顷显示", "改为 ＨＡ，再导出 ZIP", "公顷", "ＨＡ"),
    ("按平方米显示", "面积单位换成㎡", "平方米", "㎡"),
    ("按平方千米显示", "面积换算为 KM^2，再导出 ZIP", "平方公里", "KM^2"),
]


@pytest.mark.parametrize("first,words,unit,quote", SAME)
def test_K07_04_K07_06_explain_repeated_display_without_losing_revision(
    tmp_path, first, words, unit, quote
):
    app = create_app(tmp_path, "http://testserver", "local").state.service
    key = app.db.create()
    start = run(app, key, "学校周边300米缓冲，" + first, school())
    one = start["current"]
    assert "面积单位仍为" not in start["entries"][-1]["answer"]
    state = run(app, key, words)
    reply = state["entries"][-1]
    two = state["current"]
    assert two["version"] == 2 and two["query"] == one["query"]
    assert f"面积单位仍为{unit}" in reply["answer"] and reply["answer"].count("。") <= 3
    assert two["origins"]["area_unit"] == {"value": unit, "quote": quote, "source": "user", "turn": 2}
    assert two["origins"]["radius"] == one["origins"]["radius"]
    assert ("bufferBundle" in reply) == ("导出" in words)
    assert run(app, key, "撤销")["current"] == one
    assert run(app, key, "重做")["current"] == two
    for followup in ["改成半公里", "导出未覆盖面", "改成平方公里" if unit != "平方公里" else "改成亩"]:
        step = run(app, key, followup)
        assert "面积单位仍为" not in step["entries"][-1]["answer"]
    assert run(app, key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 5


REVISIONS = [
    ["把刚才的缓冲半径改成 100 米，其他条件不变，重新统计并导出。", 100, True],
    ["请把半径调整为半公里", 500, False],
    ["缓冲区半径改为 ０.２５ KM，其他不变", 250, False],
    ["半径设为三百米，再算一次", 300, False],
    ["改成 75 米", 75, False],
    ["半径改成一万二千米，重新计算", 12000, False],
    ["把缓冲区的半径改到 80 米，并导出成果包", 80, True],
    ["把半径改成 25.5 m，重新统计并导出 ZIP", 25.5, True],
    ["面积改用公顷，其他不变", "公顷", False],
    ["请把刚才的面积单位改为亩", "亩", False],
    ["把覆盖面积换算成平方千米，重新统计并导出。", "平方公里", True],
    ["改成平方公里", "平方公里", False],
    ["改用 HA，其他参数保持不变", "公顷", False],
    ["面积显示单位改为 ＨＡ", "公顷", False],
    ["面积用亩显示", "亩", False],
    ["按 km² 显示", "平方公里", False],
    ["面积换算为 KM^2，再导出 ZIP", "平方公里", True],
    ["面积单位换成㎡", "平方米", False],
    ["改回平方米", "平方米", False],
    ["面积改为 m²，重新计算", "平方米", False],
]
REJECT = [
    "",
    "100米",
    "半径改成100",
    "改成 1 00 米",
    "半径改为 0 . 5 公里",
    "半径改成一百二米",
    "半径改为1/2公里",
    "改成半公里半",
    "半径改为约100米",
    "不要把半径改成100米",
    "改为100米还是120米",
    "半径改成100米，改成200米",
    "半径改为-10米",
    "直径改成10米",
    "半径改为100平方米",
    "半径改成2米每秒",
    "半径改成50米，改投影为4548",
    "半径改为1公里，删除原数据",
    "改成5米并发送给别人",
    "改成1米，其他不变，但只统计水田",
    "改成100米，不要导出",
    "改成1e3米",
    "上一个项目的半径改为20米",
    "半径改为十米或二十米",
    "半径改为十二点三 米左右",
    "公顷",
    "面积改用",
    "不要改用公顷",
    "面积改成5亩",
    "面积改成英亩",
    "面积改成米",
    "改为1平方米",
    "面积改为一百米",
    "半径改为亩",
    "面积按亩显示，保留两位",
    "改为公顷或亩",
    "单位改成亩，导出后发邮件",
    "面积最大的一块改为亩",
    "CSV面积单位改为公顷",
    "只统计超过1亩的地块",
    "面积改为亩，半径改为50米",
    "半径改为50米，面积改成亩",
    "公顷改用亩",
    "面积改用公顷，别改其他但改写文件",
    "面积用公顷显示，不要导出",
]
BASE = {
    "title": "甲",
    "side": "all",
    "unit": "m",
    "area_unit": "亩",
    "export_uncovered": False,
    "radius": 300.0,
}


@pytest.mark.parametrize("words,value,export", REVISIONS)
def test_K07_04_K18_03_replay_revision_with_one_slot(words, value, export):
    plan = parse(words, BASE)
    assert plan.action == "buffer" and plan.buffer_zip == export
    key = "area_unit" if isinstance(value, str) else "radius"
    assert plan.query == BASE | {key: value}


@pytest.mark.parametrize("words", REJECT)
def test_K07_06_K18_03_no_partial_change_from_other_instruction(words):
    with pytest.raises(Issue):
        parse(words, BASE)


ALTERNATE = [
    ("半径改为100米", 100, None),
    ("面积改用公顷，其他不变", 100, "公顷"),
    ("改成半公里", 500, "公顷"),
    ("按平方千米显示", 500, "平方公里"),
    ("改回平方米", 500, "平方米"),
    ("面积换算成亩", 500, "亩"),
]


@pytest.mark.parametrize("initial", ["", "，按亩显示"])
def test_K07_04_K07_20_alternate_through_reopen_and_check_plain_metres(tmp_path, initial):
    def reopen():
        return create_app(tmp_path, "http://testserver", "local").state.service

    app = reopen()
    key = app.db.create()
    one = run(app, key, "学校周边300米缓冲" + initial, school())["current"]
    saved = [one]
    for turn, (words, radius, display) in enumerate(ALTERNATE, 2):
        out = run(reopen(), key, words)["current"]
        assert out["dataset"] == one["dataset"] and out["version"] == turn
        assert out["query"]["radius"] == radius
        assert out.get("displayUnit") == (display or ("亩" if initial else None))
        for k in ("radius", "area_unit"):
            if k in out["query"]:
                expected = (
                    turn
                    if out["query"][k] != saved[-1]["query"].get(k)
                    else saved[-1]["origins"][k]["turn"]
                )
                assert out["origins"][k]["turn"] == expected
        if out["query"]["radius"] == saved[-1]["query"]["radius"]:
            for k in ("area", "covered", "remaining", "zoneArea", "outside", "rows"):
                assert out[k] == saved[-1][k]
        saved.append(out)
    delivery = run(reopen(), key, "面积改用公顷，其他不变，重新统计并导出")
    last = delivery["current"]
    assert last["version"] == 8 and last["displayUnit"] == "公顷"
    info = delivery["entries"][-1]["bufferBundle"]
    with TestClient(
        create_app(tmp_path, "http://testserver", "local"), headers={"authorization": "Bearer local"}
    ) as c:
        response = c.get(
            f"/api/chats/{key}/version/8/buffer", params={"sha256": info["sha256"]}
        ).raise_for_status()
        with zipfile.ZipFile(io.BytesIO(response.content)) as z:
            data = list(csv.DictReader(io.StringIO(z.read("parcels.csv").decode("utf-8-sig"))))
    assert float(data[0]["covered_m2"]) == last["covered"] == 10000
    assert last["displayArea"] == 1
    assert run(reopen(), key, "撤销")["current"] == saved[-1]
    assert run(reopen(), key, "重做")["current"] == last
    assert run(reopen(), key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 8
