"""SQLite commits a complete immutable revision and its conversation in one transaction."""

import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from sa_spec.models import File, Json


def encode(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


class Project:
    def __init__(self, path: Path) -> None:
        self.path = path
        with closing(self.connect()) as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS chats(
                id TEXT PRIMARY KEY, label TEXT, touched INTEGER, head INTEGER DEFAULT 0,
                pending TEXT, entries TEXT DEFAULT '[]');
            CREATE TABLE IF NOT EXISTS inputs(id TEXT PRIMARY KEY, files TEXT, demo INTEGER);
            CREATE TABLE IF NOT EXISTS versions(
                chat TEXT, num INTEGER, parent INTEGER, dataset TEXT, result TEXT,
                PRIMARY KEY(chat,num));
            """)

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def create(self) -> str:
        key = uuid4().hex
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO chats(id,label,touched) VALUES(?,?,?)", (key, "", time.time_ns()))
        return key

    def chats(self) -> list[Json]:
        with closing(self.connect()) as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT id,label,head,touched/1000000 AS updated FROM chats ORDER BY touched DESC"
                )
            ]

    def read(self, key: str, num: int | None = None) -> Json:
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM chats WHERE id=?", (key,)).fetchone()
            if row is None:
                raise KeyError(key)
            head = row["head"] if num is None else num

            def result(n: int) -> Json | None:
                v = db.execute("SELECT * FROM versions WHERE chat=? AND num=?", (key, n)).fetchone()
                return (
                    None
                    if v is None
                    else {
                        "version": n,
                        "parent": v["parent"],
                        "dataset": v["dataset"],
                        **json.loads(v["result"]),
                    }
                )

            current = result(head)
            parent = result(current["parent"]) if current and current["parent"] else None
            return {
                "id": key,
                "entries": json.loads(row["entries"]),
                "pending": row["pending"],
                "current": current,
                "before": parent
                if current and parent and current["dataset"] == parent["dataset"]
                else None,
            }

    def files(self, dataset: str) -> tuple[list[File], bool]:
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM inputs WHERE id=?", (dataset,)).fetchone()
            return [File.model_validate(f) for f in json.loads(row["files"])], bool(row["demo"])

    def save(
        self,
        key: str,
        entry: Json,
        *,
        files: list[File] | None = None,
        demo: bool = False,
        pending: bool = False,
        output: Json | None = None,
        undo: bool = False,
    ) -> None:
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM chats WHERE id=?", (key,)).fetchone()
            entries = json.loads(row["entries"])
            head = row["head"]
            dataset = row["pending"]
            if files:
                dataset = uuid4().hex
                db.execute(
                    "INSERT INTO inputs VALUES(?,?,?)",
                    (dataset, encode([f.model_dump() for f in files]), demo),
                )
            if undo:
                head = db.execute(
                    "SELECT parent FROM versions WHERE chat=? AND num=?", (key, head)
                ).fetchone()[0]
                entry["version"] = head
            if output:
                if not dataset:
                    dataset = db.execute(
                        "SELECT dataset FROM versions WHERE chat=? AND num=?", (key, head)
                    ).fetchone()[0]
                number = db.execute(
                    "SELECT coalesce(max(num),0)+1 FROM versions WHERE chat=?", (key,)
                ).fetchone()[0]
                db.execute(
                    "INSERT INTO versions VALUES(?,?,?,?,?)",
                    (key, number, head, dataset, encode(output)),
                )
                head = number
                entry["version"] = head
            entries.append(entry)
            db.execute(
                "UPDATE chats SET label=?,touched=?,head=?,pending=?,entries=? WHERE id=?",
                (
                    row["label"] or entry["user"][:36],
                    time.time_ns(),
                    head,
                    dataset if pending else None,
                    encode(entries),
                    key,
                ),
            )
