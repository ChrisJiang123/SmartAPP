"""Say when the table can be mistaken for zero or complete coverage, on the right turn."""

import pytest
from test_archive_area_loss import boundary, export, saved, strip
from test_lineage import run


@pytest.mark.parametrize(
    "start,height,reason",
    [
        (10 - 1 / 65536, 1, "覆盖面积显示为零，实际大于零"),
        (9 + 1 / 65536, 1, "未覆盖面积显示为零，实际大于零"),
        (10 - 1 / 262144, 256, "覆盖率显示为 0%，实际有部分覆盖"),
        (9 + 1 / 262144, 256, "覆盖率显示为 100%，实际仍有部分未覆盖"),
    ],
)
def test_K03_04_K07_06_K18_03_warn_for_the_exported_version_only(tmp_path, start, height, reason):
    app, key, first = saved(tmp_path / "舍入说明.smartapp", boundary(strip(start, 1, height)))
    reply, _ = export(app, key)
    note = reply.losses[0]
    assert reason in note
    packed = run(app, key, "导出地块覆盖包")
    entry = packed["entries"][-1]
    assert packed["current"] == first and note in entry["answer"] and note in entry["notices"]
    assert entry["bufferBundle"]["sha256"] == reply.result["sha256"]
    assert entry["answer"].count("。") <= 3 and "仅供探索核对" in entry["answer"]
    revised = run(app, key, "把缓冲区的半径改到 20 米，并导出成果包")
    newer = revised["current"]
    assert newer["version"] == 2 and newer["remaining"] == 0
    assert (
        note not in revised["entries"][-1]["notices"] and "舍入" not in revised["entries"][-1]["answer"]
    )
    old = run(app, key, "下载第1版的缓冲区成果包")
    assert old["current"] == newer and note in old["entries"][-1]["answer"]
    assert old["entries"][-1]["bufferBundle"] == entry["bufferBundle"]
    assert "舍入" not in run(app, key, "打包缓冲区结果")["entries"][-1]["answer"]
    again = run(app, key, "把缓冲区的半径改到 10 米，并导出成果包")
    restored = again["entries"][-1]
    assert restored["bufferBundle"]["version"] == 3
    assert note in restored["notices"] and note in restored["answer"]
    assert restored["answer"].count("。") <= 3 and "仅供探索核对" in restored["answer"]
    assert run(app, key, "撤销")["current"] == newer
    assert run(app, key, "重做")["current"] == again["current"]
    audit = run(app, key, "核对本次对话")["entries"][-1]["audit"]
    assert audit["versions"] == 3 and audit["archiveReferences"] == 5


def test_K03_04_K18_03_escaping_and_rounding_are_independent(tmp_path):
    import json

    inputs = boundary(strip(10 - 1 / 65536, 1, 1))
    raw = json.loads(inputs[1].content)
    raw["features"][0]["id"] = "=编号"
    inputs[1].content = json.dumps(raw)
    app, key, first = saved(tmp_path / "编号与面积.smartapp", inputs)
    reply, rows = export(app, key)
    assert rows[0]["parcel_id"] == "'=编号"
    assert "单引号" in reply.notices[0]
    state = run(app, key, "导出地块覆盖包")
    entry = state["entries"][-1]
    assert reply.notices[0] in entry["notices"] and reply.losses[0] in entry["notices"]
    assert "地块“=编号”" in entry["answer"] and state["current"] == first
