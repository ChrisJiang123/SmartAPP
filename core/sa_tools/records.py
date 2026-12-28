"""Inspect and clear only the managed conversation tables of an open desktop project."""

import hashlib
import json
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing

from sa_data.formats import unique_object
from sa_spec.models import Issue, Json, Reply, Strict

from sa_tools.project import ProjectRef, encode, record_identity

TABLES = ("redo", "actions", "versions", "source_hashes", "inputs", "rasters", "vector_exports", "chats")


def read_settings(raw: bytes) -> Json:
    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object)
    except RecursionError as exc:
        raise ValueError from exc
    if not isinstance(data, dict):
        raise Issue("params")
    return data


def snapshot(db: sqlite3.Connection) -> Json:
    counts = {name: db.execute(f"SELECT count(*) FROM {name}").fetchone()[0] for name in TABLES}
    revision = hashlib.sha256(encode(counts).encode())
    for row in db.execute("SELECT id,touched,head,pending FROM chats ORDER BY id"):
        revision.update(encode(tuple(row)).encode())
    return {
        "revision": revision.hexdigest(),
        "chats": counts["chats"],
        "versions": counts["versions"],
        "datasets": counts["inputs"],
        "pending": db.execute("SELECT count(*) FROM chats WHERE pending IS NOT NULL").fetchone()[0],
    }


def expire(query: Strict, project: ProjectRef, step: Callable[[int], None]) -> Reply:
    days = project.retention_days
    if type(days) is not int or days < 1:
        raise Issue("denied")
    cutoff = max(0, time.time_ns() - days * 86400 * 10**9)
    step(0)
    try:
        uri = project.path.resolve().as_uri() + "?mode=rw"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA temp_store=MEMORY")
            with db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "CREATE TEMP TABLE expired AS SELECT id FROM chats WHERE touched < ?", (cutoff,)
                )
                removed = db.execute("SELECT count(*) FROM expired").fetchone()[0]
                if not removed:
                    return Reply(outcome="unchanged", result={"cleared": 0})
                step(1)
                for table in ("redo", "actions", "versions"):
                    db.execute(f"DELETE FROM {table} WHERE chat IN (SELECT id FROM expired)")
                db.execute("DELETE FROM chats WHERE id IN (SELECT id FROM expired)")
                # Pending questions retain their original input. All branches count, even after undo.
                db.execute("""
                    DELETE FROM inputs WHERE id NOT IN (
                        SELECT dataset FROM versions WHERE dataset IS NOT NULL
                        UNION SELECT pending FROM chats WHERE pending IS NOT NULL
                    )
                """)
                db.execute("DELETE FROM source_hashes WHERE id NOT IN (SELECT id FROM inputs)")
                for table, key in (("rasters", "rasterId"), ("vector_exports", "gpkgId")):
                    db.execute(f"""
                        DELETE FROM {table} WHERE sha256 NOT IN (
                            SELECT json_extract(result,'$.{key}') FROM versions
                            WHERE json_extract(result,'$.{key}') IS NOT NULL
                        )
                    """)
            pending = checkpoint_pending(db)
    except (sqlite3.Error, OSError) as exc:
        raise Issue("integrity") from exc
    return Reply(outcome="changed", result={"cleared": removed, "checkpointPending": pending})


def checkpoint_pending(db: sqlite3.Connection) -> bool:
    try:
        # secure_delete scrubs the deleted row but not every older copy left in
        # free space by prior edits. Rebuild all live pages before truncating WAL.
        db.execute("VACUUM")
        return bool(db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0])
    except sqlite3.Error:
        return True


def review(query: Strict, project: ProjectRef, step: Callable[[int], None]) -> Reply:
    step(0)
    try:
        uri = project.path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute("BEGIN")
            result = snapshot(db)
            if (
                project.reviewed_file is not None
                and record_identity(project.path) != project.reviewed_file
            ):
                raise Issue("records_changed")
    except (sqlite3.Error, OSError) as exc:
        raise Issue("integrity") from exc
    return Reply(outcome="unchanged", result=result)


def clear(query: Strict, project: ProjectRef, step: Callable[[int], None]) -> Reply:
    # An untrusted tool argument, attachment or CLI flag cannot authorize this operation.
    if not project.confirmed_revision or project.reviewed_file is None:
        raise Issue("denied")
    step(0)
    try:
        uri = project.path.resolve().as_uri() + "?mode=rw"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA temp_store=MEMORY")
            with db:
                db.execute("BEGIN IMMEDIATE")
                if record_identity(project.path) != project.reviewed_file:
                    raise Issue("records_changed")
                old = snapshot(db)
                if old["revision"] != project.confirmed_revision:
                    raise Issue("records_changed")
                step(1)
                for name in TABLES:
                    db.execute(f"DELETE FROM {name}")
            # The transaction is committed. A reader can still hold the old WAL open.
            pending = checkpoint_pending(db)
    except (sqlite3.Error, OSError) as exc:
        raise Issue("integrity") from exc
    return Reply(outcome="changed", result={"cleared": old["chats"], "checkpointPending": pending})
