"""A specific request to undo a single edit should preserve its stored predecessor."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_declared_buffer import school
from test_lineage import run


@pytest.mark.parametrize(
    "words",
    [
        "撤销刚才的修改",
        "再撤销",
        "请帮我撤销上一步",
        "请撤回上次修改。",
        "撤销上一条的修改",
        "不对，退回去！",
        "不对。帮我再撤回上一步的修改！",
        "恢复到上一版",
        "撤回上一步.",
        "回到上一版",
        "不对,请帮我再撤销上次的修改",
        "不对，撤销刚才修改",
        "退回",
        "上一版",
    ],
)
def test_K07_15_K18_03_one_edit(words):
    assert parse(words, None).action == "undo"


@pytest.mark.parametrize(
    "words",
    [
        "不要撤销",
        "撤销三次",
        "再撤销两次",
        "帮我撤销并导出",
        "请撤销上一步再改成100米",
        "上一步的修改",
        "撤销别的对话",
        "撤销刚才的修改并恢复上一操作",
    ],
)
def test_K07_15_no_implicit_undo_or_partial_edit(words):
    with pytest.raises(Issue):
        parse(words, {"radius": 100})


@pytest.mark.parametrize("unit", ["", "，按亩显示"])
def test_K18_03_K07_15_alternate_distance_and_unit_across_reopens(tmp_path, unit):
    path = tmp_path / "前一版.smartapp"
    key = Project(path).create()

    def send(words):
        return run(Service(Project(path)), key, words)

    first = run(
        Service(Project(path)), key, "学校周边三百米做缓冲区，按地块统计覆盖面积" + unit, school()
    )["current"]
    assert first["query"]["radius"] == 300
    changed = send("把半径改成100米，重新统计并导出")
    second = changed["current"]
    assert second["query"]["radius"] == 100 and second["version"] == 2
    assert changed["entries"][-1]["bufferBundle"]["version"] == 2
    third = send("面积改用公顷")["current"]
    assert third["displayUnit"] == "公顷" and third["rows"] == second["rows"]
    for words, expected in [
        ("撤销刚才的修改", second),
        ("再撤销", first),
        ("重做", second),
        ("恢复刚才的修改", third),
        ("回到上一版", second),
    ]:
        restored = send(words)
        assert restored["current"] == expected
        assert "bufferBundle" not in restored["entries"][-1]
    assert send("核对本次对话")["entries"][-1]["audit"]["versions"] == 3


@pytest.mark.parametrize(
    "words", ["撤销刚才的修改", "上一版", "撤销", "请帮我再撤回", "重做", "取消撤销"]
)
def test_K01_08_K03_04_history_command_never_drops_new_files_silently(tmp_path, words):
    app = Service(Project(tmp_path / "另一个文件.smartapp"))
    key = app.db.create()
    one = run(app, key, "学校周边三百米做缓冲区", school())["current"]
    two = run(app, key, "改成100米")["current"]
    assert run(app, key, "撤销")["current"] == one
    blocked = run(app, key, words, school())
    assert blocked["current"] == one
    assert "附件" in blocked["entries"][-1]["answer"]
    assert run(app, key, "重做")["current"] == two
