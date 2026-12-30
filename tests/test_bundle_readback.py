"""Check every exported byte, including failures at a late chunk boundary."""

import io
from zipfile import BadZipFile, ZipExtFile, ZipFile

import pytest
from sa_data import result_archive as archive
from sa_spec.models import Issue


@pytest.mark.parametrize("files", [{}, {"checks.csv": b""}, {"map.tif": b"123", "index.csv": b""}])
def test_K18_03_no_empty_members_or_empty_zip(files):
    with pytest.raises(Issue, match="integrity"):
        archive.bundle(files)


@pytest.mark.parametrize("mode", ["change", "eof", "bad", "short", "extra", "disk"])
def test_K18_03_verify_tail_and_translate_read_failures(monkeypatch, mode):
    original = ZipExtFile.read

    def read(self, n=-1):
        data = original(self, n)
        if self.name != "last.tif":
            return data
        if mode == "eof":
            raise EOFError
        if mode == "bad":
            raise BadZipFile
        if mode == "disk":
            raise OSError
        if data.endswith(b"q"):
            if mode == "extra":
                return data + b"a"
            return data[:-1] + (b"x" if mode == "change" else b"")
        return data

    monkeypatch.setattr(ZipExtFile, "read", read)
    with pytest.raises(Issue, match="integrity"):
        archive.bundle({"a.txt": b"abc", "last.tif": bytes(2**21) + b"q"})


def test_K18_03_large_export_check_does_not_materialize_two_full_images(monkeypatch):
    raw = bytes(2**21) + b"z"
    files = {"中文.csv": "点号".encode(), "map.tif": raw}
    original = ZipExtFile.read
    reads = []

    def read(self, n=-1):
        if self.name == "map.tif":
            assert 0 < n < len(raw)
            reads.append(n)
        return original(self, n)

    with monkeypatch.context() as patch:
        patch.setattr(ZipExtFile, "read", read)
        data = archive.bundle(files)
    assert len(reads) > 1
    assert archive.bundle(files) == data
    with ZipFile(io.BytesIO(data)) as z:
        assert z.namelist() == list(files)
        assert all(z.read(k) == v for k, v in files.items())
