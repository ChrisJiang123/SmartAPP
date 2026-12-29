"""Ensure checks use the same prefix rule for dynamic headers and streamed data."""

import csv
import io

import pytest
from sa_data import result_archive
from sa_spec.models import Issue


def read(raw):
    return list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True))


def test_K18_03_dynamic_headers_and_values_use_the_same_escape():
    cells = ["=1", "+1", "-1", "@A", "'x", "  =2", "普通字段", '中文,"号']
    raw = result_archive.checked_table(cells, [iter(cells)])
    header, row = read(raw)
    assert header == row
    assert [value.removeprefix("'") for value in header] == cells
    assert header[:6] == ["'" + value for value in cells[:6]]


def test_K18_03_single_pass_does_not_alias_reused_rows():
    def points():
        row = [None, None]
        for key, value in [("001", -1.5), ("002", 0), ("'003", None)]:
            row[:] = [key, value]
            yield row

    data = read(result_archive.checked_table(["点号", "高差"], points()))
    assert data == [["点号", "高差"], ["001", "-1.5"], ["002", "0"], ["''003", ""]]


@pytest.mark.parametrize("damage", ["unescaped", "extra", "wrong", "truncated", "no_bom"])
def test_K18_03_unescaped_dynamic_header_or_missing_bytes_blocks_delivery(damage, monkeypatch):
    writer = result_archive.csv_bytes

    def corrupt(header, rows):
        raw = writer(header, rows)
        if damage == "unescaped":
            return raw.replace(b"'=id", b"=id", 1)
        if damage == "extra":
            return raw.replace(b"'=id", b"''=id", 1)
        if damage == "wrong":
            return raw.replace(b"'=id", b"'=ID", 1)
        if damage == "truncated":
            return raw.split(b"\r\n")[0]
        return raw[3:]

    monkeypatch.setattr(result_archive, "csv_bytes", corrupt)
    with pytest.raises(Issue, match="integrity"):
        result_archive.checked_table(["=id", "val"], [["=id", -1.5]])
