"""Input bytes must have one canonical representation before processing or recording."""

import base64
import hashlib

import pytest
from sa_agent.work import Service
from sa_spec.models import File, Issue
from sa_tools.project import Project, fingerprint
from sa_tools.registry import execute
from test_archive import sample_zip
from test_bands import image
from test_csv_points import table
from test_lineage import run


@pytest.mark.parametrize(
    "encoded", ["YQ===", "YR==", "YWJ=", "YWJj====", "YWJj=", "A", "ab=Z", "YQ==\n", "中文"]
)
def test_K01_04_K18_03_reject_noncanonical_input_without_fingerprint(encoded):
    bad = File(name="points.csv", content=encoded)
    with pytest.raises(Issue):
        fingerprint([bad])
    assert execute("data.check", {}, [bad]).error == "csv_encoding"


def alias(item):
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    text = item.content
    if text.endswith("="):
        index = len(text.rstrip("=")) - 1
        symbol = alphabet[alphabet.index(text[index]) + 1]
        altered = text[:index] + symbol + text[index + 1 :]
    else:
        altered = text + "="
    assert base64.b64decode(text) == base64.b64decode(altered)
    return item.model_copy(update={"content": altered})


@pytest.mark.parametrize(
    ("cmd", "original", "reason"),
    [
        ("data.check", table("id,E,N,EPSG\n01,500000,3300000,4547"), "csv_encoding"),
        ("rs.bands", image(["B04", "B08"]), "raster"),
        ("data.unpack", sample_zip(), "zip_invalid"),
    ],
)
def test_K01_02_K18_03_bytes_equal_but_invalid_transport_cannot_be_accepted(cmd, original, reason):
    before = original.model_copy(deep=True)
    valid = execute(cmd, {}, [original])
    assert not valid.error and valid.result
    refused = execute(cmd, {}, [alias(original)])
    assert refused.error == reason and not refused.result
    assert original == before


@pytest.mark.parametrize("length", [1, 2, 3, 4, 5, 6, 7, 8, 1024, 1025, 1026])
def test_K01_04_original_digest_and_size_for_each_padding_length(length):
    raw = bytes(i % 256 for i in range(length))
    file = File(name="原件.tif", content=base64.b64encode(raw).decode())
    data = fingerprint([file])[0]
    assert data["bytes"] == length and data["sha256"] == hashlib.sha256(raw).hexdigest()


def test_K01_04_K18_03_invalid_input_does_not_become_pending_or_replace_version(tmp_path):
    app = Service(Project(tmp_path / "原件.smartapp"))
    k = app.db.create()
    file = table("id,E,N,EPSG\n01,500000,3300000,4547")
    first = run(app, k, "转成经纬度", [file])["current"]
    assert first
    invalid = run(app, k, "转成经纬度", [alias(file)])
    assert invalid["current"] == first and not invalid["pending"]
    assert "编码" in invalid["entries"][-1]["answer"]
    assert run(app, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 1
