"""Open only a complete, closed project directory chosen at desktop launch."""

import hashlib
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from sa_spec.models import Issue

from sa_tools.project import Project, record_identity
from sa_tools.snapshot import has_journal


def tables(db: sqlite3.Connection) -> dict[str, str]:
    return dict(db.execute("SELECT name,sql FROM sqlite_schema WHERE sql IS NOT NULL"))


def open_existing(root: Path) -> Project:
    path = root / "project.db"
    if root.suffix.lower() != ".smartapp" or not root.is_absolute():
        raise Issue("project_scope")
    try:
        identity = record_identity(path)
        for folder in (root, root / "data", root / "agents", root / "deliverables"):
            if not folder.is_dir() or folder.is_symlink() or folder.is_junction():
                raise Issue("project_scope")
        for suffix in ("-wal", "-shm", "-journal"):
            sidecar = path.with_name(path.name + suffix)
            if sidecar.is_symlink() or sidecar.exists():
                record_identity(sidecar)
        # Include committed WAL pages. With no journal, avoid creating one during inspection.
        journal = has_journal(path)
        params = "?mode=ro" if journal else "?mode=ro&immutable=1"
        with (
            closing(sqlite3.connect(path.resolve().as_uri() + params, uri=True)) as source,
            closing(sqlite3.connect(":memory:")) as current,
        ):
            source.execute("PRAGMA trusted_schema=OFF")
            Project.schema(current)
            if tables(source) != tables(current) or source.execute("PRAGMA quick_check").fetchall() != [
                ("ok",)
            ]:
                raise Issue("integrity")
        if record_identity(path) != identity or (not journal and has_journal(path)):
            raise Issue("project_scope")
        return Project(root)
    except (OSError, sqlite3.DatabaseError) as exc:
        raise Issue("integrity") from exc


def retention_file(home: Path, project: Path) -> Path:
    name = hashlib.sha256(os.fsencode(os.path.normcase(str(project.resolve())))).hexdigest()
    return home / ("retention-" + name + ".json")
