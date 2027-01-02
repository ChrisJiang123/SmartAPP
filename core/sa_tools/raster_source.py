"""Read stored raster layers in the transaction that selected their version."""

import sqlite3
from collections.abc import Buffer, Callable, Iterator
from contextlib import contextmanager
from io import BufferedReader, RawIOBase
from typing import IO, NamedTuple

from sa_spec.models import File, Issue, Json


class _Raster(RawIOBase):
    """Adapt a read-only SQLite blob to the binary streams used by TIFF and ZIP."""

    def __init__(self, data: sqlite3.Blob) -> None:
        super().__init__()
        self._data = data

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._data.tell()

    def seek(self, offset: int, whence: int = 0, /) -> int:
        self._data.seek(offset, whence)
        return self.tell()

    def readinto(self, buffer: Buffer, /) -> int:
        target = memoryview(buffer).cast("B")
        chunk = self._data.read(len(target))
        target[: len(chunk)] = chunk
        return len(chunk)


class RevisionSource(NamedTuple):
    db: sqlite3.Connection
    files: Callable[[], list[File]]

    @contextmanager
    def raster(self, result: Json) -> Iterator[IO[bytes]]:
        key = result.get("rasterId")
        if not isinstance(key, str):
            raise Issue("integrity")
        row = self.db.execute(
            "SELECT rowid FROM rasters WHERE sha256=? AND typeof(content)='blob'", (key,)
        ).fetchone()
        if row is None:
            raise Issue("integrity")
        with (
            self.db.blobopen("rasters", "content", row[0], readonly=True) as data,
            BufferedReader(_Raster(data)) as stream,
        ):
            yield stream
