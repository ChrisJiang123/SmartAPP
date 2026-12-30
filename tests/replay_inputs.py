"""Replay archived attachment sizes and decoding without loading a customer project."""

import argparse
import ast
import hashlib
from collections.abc import Callable
from pathlib import Path

from replay_change import run as run_tests
from replay_professional import select
from sa_data.encoded import binary, decode_blocks, decoded_size
from sa_spec.models import File
from sa_tools.registry import execute

HASHES = {
    "smartgis/input_files.py": "ef9206fbe410abb862414da3ab4ac282ef4abfe19e1d587137ec923c03d33c0c",
    "tests/test_input_contract.py": "3b0bc5fcfdf6f8336de512d41b2657fa10047caff1435f982473079f9b68e5fc",
}


def compare(encoded: dict[str, str], reference: dict[str, bytes]) -> None:
    assert encoded.keys() == reference.keys()
    for key, raw in reference.items():
        text = encoded[key]
        assert decoded_size(text) == len(raw)
        assert binary(text) == raw
        assert decode_blocks(text) == raw


def reject(text: str) -> None:
    for read in (decoded_size, binary, decode_blocks):
        try:
            read(text)
        except ValueError:
            continue
        raise AssertionError("错误的附件被接受")
    files = [File(name="一期.tif", content="YQ=="), File(name="二期.tif", content=text)]
    result = execute("rs.check_pair", {"band": 1}, files)
    assert result.error == "raster" and not result.result


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    contract = ast.parse(sources["tests/test_input_contract.py"])
    (invalid,) = [
        ast.literal_eval(node.iter)
        for node in ast.walk(contract)
        if isinstance(node, ast.For)
        and isinstance(node.target, ast.Name)
        and node.target.id == "invalid"
    ]
    return "\n\n".join(
        [
            """from __future__ import annotations
import base64
import binascii
import itertools
from unittest.mock import patch
import pytest
from sa_data.encoded import binary, decode_blocks, decoded_size
from replay_inputs import compare, reject
class Labels:
    def __getattr__(self,name):return name
zh_cn=Labels()
class Problem(ValueError):
    pass""",
            *select(sources["smartgis/input_files.py"], ("_original_size", "decode")),
            "INVALID=" + repr(invalid),
            CASES,
        ]
    )


CASES = r"""
@pytest.mark.parametrize("sizes",list(itertools.product(range(1,9),repeat=3)))
def test_boundary(sizes):
    files={key:bytes(range(size)) for key,size in zip(("before","after","parcels"),sizes,strict=True)}
    texts={key:base64.b64encode(raw).decode() for key,raw in files.items()}
    original=texts.copy()
    reference=decode(texts,per_file=8,total=24)
    assert reference==files
    compare(texts,reference)
    # Apply only the archived fixture's own limits. The current application
    # uses available memory instead of the historical fixed byte cap.
    lengths=[decoded_size(text) for text in texts.values()]
    if max(lengths)>7 or sum(lengths)>15:
        reason="INPUT_SIZE" if max(lengths)>7 else "INPUT_TOTAL"
        with pytest.raises(Problem,match=reason):
            decode(texts,per_file=7,total=15)
    else:
        assert decode(texts,per_file=7,total=15)==files
    assert texts==original


@pytest.mark.parametrize("length",[*range(1,257),24575,24576,24577,49151,49152,49153])
def test_values_and_frame_edges(length):
    raw=bytes(i%256 for i in range(length))
    encoded={"image":base64.b64encode(raw).decode("ascii")}
    original=decode(encoded,per_file=length,total=length)
    assert original["image"]==raw
    compare(encoded,original)


@pytest.mark.parametrize("value",INVALID)
def test_invalid(value):
    with pytest.raises(Problem,match="INPUT_ENCODING"):
        decode({"points":value},per_file=256,total=256)
    reject(value)


@pytest.mark.parametrize("wrong",[b"",b"ab",b"abcd"])
def test_length_mismatch(wrong):
    with patch("base64.b64decode",return_value=wrong):
        with pytest.raises(Problem):
            decode({"image":"YWJj"},per_file=3,total=3)
        with pytest.raises(ValueError):
            binary("YWJj")
        with pytest.raises(ValueError):
            decode_blocks("YWJj")
"""


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run_tests(cli.parse_args().archive, prepare))
