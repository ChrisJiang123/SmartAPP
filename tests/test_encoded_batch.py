"""Check all encoded attachments before allocating a decoded copy of the first one."""

import base64

import pytest
from sa_data import memory
from sa_spec.models import File
from sa_tools.registry import execute
from test_change import pair
from test_file_encoding import alias
from test_zonal import PARAMS


def encoded(length, index):
    data = base64.b64encode(bytes(length)).decode()
    return File(name=f"{index}.tif" if index < 2 else "地块.gpkg", content=data)


@pytest.mark.parametrize("sizes", [(16, 16, 3), (15, 16, 4), (16, 16, 4), (1, 17, 17), (1, 1, 33)])
def test_K01_03_K18_03_complete_decode_budget_before_first_member(sizes, monkeypatch):
    batch = [encoded(length, i) for i, length in enumerate(sizes)]
    before = [f.model_copy(deep=True) for f in batch]
    monkeypatch.setattr(memory, "available", lambda: 34 + max(len(f.content) for f in batch))

    def unexpected(*args, **kwargs):
        pytest.fail("precheck must not decode a member")

    monkeypatch.setattr(base64, "b64decode", unexpected)
    reply = execute("rs.zonal", PARAMS, batch)
    assert reply.error == "batch_memory" and not reply.result and batch == before


@pytest.mark.parametrize("order", [0, 1])
def test_K01_03_K18_03_bad_padding_anywhere_prevents_decode(monkeypatch, order):
    batch = pair()
    batch[order] = alias(batch[order])

    def unexpected(*args, **kwargs):
        pytest.fail("invalid input batch must not be decoded")

    monkeypatch.setattr(base64, "b64decode", unexpected)
    out = execute("rs.check_pair", {"band": 1}, batch)
    assert out.error == "raster" and not out.result


def test_K01_03_K18_03_unavailable_memory_and_exact_padding_boundary(monkeypatch):
    batch = pair()
    exact = sum(len(base64.b64decode(f.content)) for f in batch) + max(len(f.content) for f in batch)

    def unavailable():
        raise OSError

    monkeypatch.setattr(memory, "available", unavailable)
    assert execute("rs.check_pair", {"band": 1}, batch).error == "batch_memory"
    monkeypatch.setattr(memory, "available", lambda: exact - 1)
    assert execute("rs.check_pair", {"band": 1}, batch).error == "batch_memory"
    monkeypatch.setattr(memory, "available", lambda: exact)
    response = execute("rs.check_pair", {"band": 1}, batch)
    assert response.outcome == "unchanged" and not response.error
