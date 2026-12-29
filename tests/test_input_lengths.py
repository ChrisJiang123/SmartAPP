"""Original attachment lengths must survive both the single and streamed readers."""

import base64
from io import DEFAULT_BUFFER_SIZE
from itertools import product

import pytest
from sa_data import memory
from sa_data.encoded import binary, check_batch, decode_blocks
from sa_spec.models import File, Issue
from sa_tools.project import fingerprint
from sa_tools.registry import execute


@pytest.mark.parametrize("reader", [binary, decode_blocks])
@pytest.mark.parametrize("wrong", [b"", b"ab", b"abcd"])
def test_K01_04_K18_03_decode_requires_exact_result_length(monkeypatch, reader, wrong):
    monkeypatch.setattr(base64, "b64decode", lambda *args, **kwargs: wrong)
    with pytest.raises(ValueError):
        reader("YWJj")


def test_K18_03_invalid_block_stops_before_second_read(monkeypatch):
    encoded = base64.b64encode(bytes(3 * DEFAULT_BUFFER_SIZE + 1)).decode()
    calls = []

    def drift(text, *, validate):
        calls.append(len(text))
        return bytes(3 * DEFAULT_BUFFER_SIZE - 1) if len(calls) == 1 else bytes(2)

    monkeypatch.setattr(base64, "b64decode", drift)
    with pytest.raises(ValueError):
        decode_blocks(encoded)
    assert calls == [4 * DEFAULT_BUFFER_SIZE]


def test_K01_04_K18_03_truncation_never_fingerprinted_or_processed(monkeypatch):
    file = File(name="点.csv", content="YWJj")
    monkeypatch.setattr(base64, "b64decode", lambda *args, **kwargs: b"ab")
    with pytest.raises(Issue):
        fingerprint([file])
    assert execute("data.check", {}, [file]).error == "csv_encoding"


@pytest.mark.parametrize("reader", [binary, decode_blocks])
def test_K18_03_byte_values_padding_and_block_edges(reader):
    for length in [*range(1, 257), *(3 * DEFAULT_BUFFER_SIZE + i for i in range(-3, 5))]:
        raw = bytes(range(256)) * (length // 256) + bytes(range(length % 256))
        assert reader(base64.b64encode(raw).decode()) == raw
    for bad in ("YQ=+", "YQ==YQ==", "YQ======", "Zg==\r\n", "!!!=", "====", "中文文件", "Zm9="):
        with pytest.raises(ValueError):
            reader(bad)


def test_K01_03_K18_03_batch_padding_exact_memory_for_three_inputs(monkeypatch):
    names = ("前.tif", "后.tif", "地块.gpkg")
    monkeypatch.setattr(memory, "available", lambda: budget)
    for sizes in product(range(1, 9), repeat=3):
        files = [
            File(name=name, content=base64.b64encode(bytes(range(size))).decode())
            for name, size in zip(names, sizes, strict=True)
        ]
        saved = [item.model_copy(deep=True) for item in files]
        budget = sum(sizes) + max(len(item.content) for item in files)
        check_batch(files)
        budget -= 1
        with pytest.raises(Issue, match="batch_memory"):
            check_batch(files)
        assert files == saved
