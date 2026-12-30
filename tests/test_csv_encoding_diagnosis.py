"""Report the decoding problem before inspecting individual fields or fitting coordinates."""

import base64
import codecs

import pytest
from sa_agent.work import Service
from sa_spec.models import File
from sa_tools.project import Project
from sa_tools.registry import execute
from test_csv_points import table
from test_lineage import run
from test_survey import Q


def doc(raw, codec=None):
    return File(name="点位.csv", content=base64.b64encode(raw).decode(), codec=codec)


def invalid_tables():
    text = "id,E,N,EPSG\r\nPRIVATE-ID,500000,3300000,4547"
    for width in (16, 32):
        for order in ("le", "be"):
            encoding = f"utf-{width}-{order}"
            raw = getattr(codecs, f"BOM_UTF{width}_{order.upper()}") + text.encode(encoding)
            for chosen in (None, "gb18030"):
                yield doc(raw, chosen), f"UTF-{width}"
    yield doc(text.encode("utf-8-sig"), "gbk"), "GBK"
    yield doc(text.encode("utf-8-sig"), "gb18030"), "GB18030"
    yield doc(text.encode("utf-8-sig") + b"\xff"), "UTF-8 标记"
    yield doc(text.encode() + b"\x00"), "空字节"
    yield doc((text + "\ufffd").encode("utf-8-sig")), "替换字符"
    yield doc((text + "\ufffd").encode("gb18030"), "gb18030"), "替换字符"
    yield doc((text + "𠮷").encode("gb18030"), "gbk"), "GBK"
    yield doc(text.encode() + b"\xff", "utf-8"), "UTF-8"
    yield doc(text.encode() + b"\xff"), "无法无损读取"


@pytest.mark.parametrize("item,reason", list(invalid_tables()))
def test_K01_03_K18_03_same_private_reason_in_drop_check_and_fit(item, reason):
    original = item.model_dump()
    layer = execute("data.summary", {}, [item]).result["layers"][0]
    assert layer["issues"] == ["csv_encoding"]
    message = layer["detail"]
    assert reason in message and "编码" in message
    assert not any(word in message for word in ("PRIVATE-ID", "500000", "3300000", "Traceback"))
    for name, params in [("data.check", {}), ("survey.fit", Q)]:
        reply = execute(name, params, [item])
        assert reply.error == "csv_encoding" and not reply.choice and not reply.result
        assert reply.notices == [message]
    assert item.model_dump() == original


def test_K18_03_K01_04_keep_old_version_and_accept_a_clean_copy(tmp_path):
    svc = Service(Project(tmp_path / "坐标.smartapp"))
    k = svc.db.create()
    text = "id,E,N,EPSG\nS,500000,3300000,4547"
    first = run(svc, k, "转成经纬度", [table(text)])["current"]
    assert first
    answer = run(svc, k, "转成经纬度", [table(text, "utf-16")])
    assert answer["current"] == first and not answer["pending"]
    assert "UTF-16" in answer["entries"][-1]["answer"] and "UTF-8" in answer["entries"][-1]["answer"]
    assert len(svc.db.lineage(k, 1)) == 1
    next_read = run(svc, k, "转成经纬度", [table(text.replace("500000", "500001"))])
    assert next_read["current"] != first
    assert len(svc.db.lineage(k, 2)) == 2
