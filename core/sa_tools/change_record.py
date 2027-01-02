"""Check early change-map counts against the dimensions of the original grid."""

import sqlite3
from collections.abc import Callable
from io import BufferedIOBase
from typing import NamedTuple
from zipfile import BadZipFile, ZipFile

from sa_spec.models import File, Issue, Json

from sa_tools.stored_json import stored_number, stored_positive


class RevisionSource(NamedTuple):
    db: sqlite3.Connection
    files: Callable[[], list[File]]


class _Archive(BufferedIOBase):
    """Give ZipFile a seekable view of a read-only SQLite blob."""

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

    def read(self, size: int | None = -1, /) -> bytes:
        return self._data.read(-1 if size is None else size)


def _tables(result: Json, table: Json, db: sqlite3.Connection) -> None:
    from sa_data.change_review import verify_saved_classes, verify_saved_tables, verify_saved_validity

    key = result.get("rasterId")
    if not isinstance(key, str):
        raise Issue("integrity")
    row = db.execute(
        "SELECT rowid FROM rasters WHERE sha256=? AND typeof(content)='blob'", (key,)
    ).fetchone()
    if row is None:
        raise Issue("integrity")
    try:
        # The preview only needs the CSV records. Downloads still verify
        # the complete file digest in the same transaction.
        with (
            db.blobopen("rasters", "content", row[0], readonly=True) as data,
            _Archive(data) as stream,
            ZipFile(stream) as archive,
        ):
            if "zonal" in result:
                verify_saved_tables(archive, result["zonal"])
            else:
                verify_saved_classes(archive, result["stats"])
                verify_saved_validity(archive, table, early="validity" not in result)
    except (BadZipFile, OSError, EOFError, ValueError, RuntimeError, OverflowError) as exc:
        raise Issue("integrity") from exc


def check_legacy_change(result: Json, source: RevisionSource) -> None:
    from sa_data.pixel_table import change_metrics, change_table
    from sa_data.result_archive import canonical

    stats = result.get("stats")
    if not isinstance(stats, dict):
        raise Issue("integrity")
    total = stored_positive(result, "width") * stored_positive(result, "height")
    if stored_positive(stats, "windows") > total:
        raise Issue("integrity")
    changed = result.get("count")
    if type(changed) is not int or changed != stats.get("changed"):
        raise Issue("integrity")
    # Equal numeric values alone would also accept true in place of 1 m².
    stored_number(stats, "area")
    try:
        # The original results already recorded all four validity classes,
        # even before the full-grid table was saved with the preview.
        table = change_table(stats, total)
        rates, metrics = change_metrics(changed, stats["valid"], total, stats["pixelArea"])
        # The table, rates and captions shipped at different times. An absent
        # section is allowed, but an existing one must be complete and typed.
        for key, expected in (("validity", table), ("rates", rates), ("metrics", metrics)):
            if key in result and canonical(result[key]) != canonical(expected):
                raise Issue("integrity")
        if "zonal" in result:
            from sa_tools.zone_record import check_zones

            check_zones(result["zonal"], stats)
            if "parcels" in result["zonal"]:
                from sa_data.zone_drawing import check_drawing

                check_drawing(result, source.files())
        _tables(result, table, source.db)
    except (ValueError, TypeError, OverflowError) as exc:
        raise Issue("integrity") from exc
