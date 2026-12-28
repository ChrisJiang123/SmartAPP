"""Snapshots of previous projects for migrations and read-only CLI operations."""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from shutil import copyfile

from sa_spec.models import Issue


def has_journal(path: Path) -> bool:
    return any(path.with_name(path.name + suffix).exists() for suffix in ("-wal", "-shm", "-journal"))


def copy_closed(path: Path, clone: Path, copy: Callable[[Path, Path], object]) -> None:
    before = path.stat()
    copy(path, clone)
    after = path.stat()
    if (
        has_journal(path)
        or before.st_ino != after.st_ino
        or before.st_mtime_ns != after.st_mtime_ns
        or before.st_size != after.st_size
        or clone.stat().st_size != after.st_size
    ):
        raise Issue("integrity")


def previous_project(source: Path, clone: Path) -> None:
    if has_journal(source):
        with (
            closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as old,
            closing(sqlite3.connect(clone)) as new,
        ):
            old.backup(new)
    else:
        copy_closed(source, clone, copyfile)
    with closing(sqlite3.connect(clone)) as checked:
        if checked.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise Issue("integrity")
        columns = {row[1] for row in checked.execute("PRAGMA table_info(chats)")}
        if not {"id", "label", "touched", "head", "pending", "entries"} <= columns:
            raise Issue("integrity")
