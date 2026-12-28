"""Preserve Chinese attributes with four-byte characters and explicit encoding choices."""

import base64

import pytest
from sa_data.shp import decode
from sa_tools.registry import execute
from test_archive import zipped
from test_cli import invoke
from test_gis import Q, files
from test_shp import point


@pytest.mark.parametrize("label", ["GB18030", "gb18030", "\ufeffGB18030\r\n", None])
def test_K01_02_K01_03_supplementary_ideograph_and_zip(label):
    name = "测区𠀀地块"
    f = point("gb18030", name, label)
    original = [file.model_dump() for file in f]
    read, notice = decode({"." + p.name.rsplit(".", 1)[-1]: p for p in f})
    assert name in read.content and "GB18030" in notice
    archive = zipped({"临时资料/" + p.name: base64.b64decode(p.content) for p in f})
    for inputs in (f, [archive]):
        check = execute("data.summary", {}, inputs)
        assert not check.error and not check.result["issues"]
        assert "GB18030" in check.result["summary"]
        report = execute("data.check", {}, inputs)
        assert not report.error and "GB18030" in str(report.notices)
        out = execute("gis.near", Q, inputs + [files()[1]])
        assert not out.error and out.result["count"] == 1
    assert [file.model_dump() for file in f] == original


def test_K01_03_ambiguous_shp_does_not_offer_identical_decodings():
    choice = execute("data.check", {}, point("gbk", "水源")).choice
    assert list(choice["options"]) == ["utf-8", "gbk"]
    assert "水源" in choice["options"]["gbk"]
    assert execute("data.check", {}, point("gb18030", "测区𠀀", "GBK")).error == "encoding"
    assert execute("data.check", {}, point("gb18030", "测区𠀀", "unknown")).error == "encoding"


def test_K01_03_explicit_different_codec_reported(tmp_path):
    f = point("gbk", "地块", "UTF-8")
    f[0] = f[0].model_copy(update={"codec": "gbk"})
    result = execute("data.check", {}, f)
    assert not result.error and "CPG" in str(result.notices) and "UTF-8" in str(result.notices)
    assert "GBK" in str(result.notices)
    inputs = []
    for file in f:
        dest = tmp_path / file.name
        dest.write_bytes(base64.b64decode(file.content))
        inputs.extend(["--input", str(dest)])
    status, doc = invoke("data.check", "--params", "{}", "--encoding", "gbk", *inputs)
    assert status == 0 and "CPG" in str(doc["results"][0]["notices"])
