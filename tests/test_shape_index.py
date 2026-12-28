"""Read-only checks for SHP/SHX agreement before DBF decoding."""

from base64 import b64decode, b64encode
from struct import pack_into

import pytest
from sa_tools.registry import execute
from test_shp import point


def alter(suffix, position, value):
    files = point("utf8", "地块", "65001")
    member = next(f for f in files if f.name.endswith(suffix))
    raw = bytearray(b64decode(member.content))
    pack_into("<i" if position in (28, 32, 108) else ">i", raw, position, value)
    member.content = b64encode(raw).decode()
    return files


@pytest.mark.parametrize(
    ("suffix", "position", "value"),
    [
        ("shx", 0, 0),
        ("shx", 24, 50),
        ("shx", 28, 2000),
        ("shx", 32, 3),
        ("shx", 100, 51),
        ("shx", 104, 8),
        ("shx", 104, -1),
        ("shp", 0, 1),
        ("shp", 24, 90000),
        ("shp", 28, 1),
        ("shp", 100, 7),
        ("shp", 104, 12),
        ("shp", 108, 5),
    ],
)
def test_K01_03_reject_wrong_record_or_header(suffix, position, value):
    group = alter(suffix, position, value)
    original = [s.content for s in group]
    assert execute("data.check", {}, group).error == "shp_index"
    assert original == [s.content for s in group]


def test_K01_03_no_shx_works_with_consecutive_records():
    group = point("utf8", "地块", "65001")
    result = execute("data.check", {}, group)
    no_index = execute("data.check", {}, [f for f in group if not f.name.endswith("shx")])
    assert not result.error and not no_index.error
    assert no_index.result["layers"] == result.result["layers"]
