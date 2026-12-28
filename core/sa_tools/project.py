"""SQLite commits a complete immutable revision and its conversation in one transaction."""

import base64
import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from sa_spec.models import File, Issue, Json


def encode(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def fingerprint(files: list[File]) -> list[Json]:
    sources = []
    for file in files:
        data = file.content.encode("utf-8")
        if Path(file.name).suffix.lower() in {".shp", ".dbf", ".shx", ".prj", ".cpg", ".csv"}:
            try:
                data = base64.b64decode(data, validate=True)
            except ValueError as exc:
                raise Issue("parts") from exc
        sources.append(
            {
                "name": file.name,
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
                **file.model_dump(include={"codec", "source_epsg", "xy_order"}, exclude_none=True),
            }
        )
    return sources


class Project:
    def __init__(self, path: Path, *, legacy: Path | None = None) -> None:
        path.mkdir(parents=True, exist_ok=True)
        self.path = path / "project.db"
        for child in ("data", "deliverables", "agents"):
            (path / child).mkdir(exist_ok=True)
        if not self.path.exists() and legacy is not None and legacy.is_file():
            # Backup includes committed WAL pages. Keep the previous project intact.
            temp = path / (uuid4().hex + ".tmp")
            with (
                closing(sqlite3.connect(legacy.resolve().as_uri() + "?mode=ro", uri=True)) as old,
                closing(sqlite3.connect(temp)) as new,
            ):
                old.backup(new)
                if new.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise Issue("integrity")
            temp.rename(self.path)
        with closing(self.connect()) as db, db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS chats(
                id TEXT PRIMARY KEY, label TEXT, touched INTEGER, head INTEGER DEFAULT 0,
                pending TEXT, entries TEXT DEFAULT '[]');
            CREATE TABLE IF NOT EXISTS inputs(id TEXT PRIMARY KEY, files TEXT, demo INTEGER);
            CREATE TABLE IF NOT EXISTS source_hashes(id TEXT PRIMARY KEY,sources TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS actions(chat TEXT,num INTEGER,command TEXT,PRIMARY KEY(chat,num));
            CREATE TABLE IF NOT EXISTS redo(seq INTEGER PRIMARY KEY,chat TEXT,num INTEGER);
            CREATE TABLE IF NOT EXISTS versions(
                chat TEXT, num INTEGER, parent INTEGER, dataset TEXT, result TEXT,
                PRIMARY KEY(chat,num));
            """)
            for row in db.execute(
                "SELECT id,files FROM inputs WHERE id NOT IN (SELECT id FROM source_hashes)"
            ):
                data = [File.model_validate(f) for f in json.loads(row["files"])]
                db.execute(
                    "INSERT OR IGNORE INTO source_hashes VALUES(?,?)",
                    (row["id"], encode(fingerprint(data))),
                )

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
                if current
                and parent
                and current["dataset"] == parent["dataset"]
                and current["crs"] == parent["crs"]
                else None,
            }

    def files(self, dataset: str) -> tuple[list[File], bool]:
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM inputs WHERE id=?", (dataset,)).fetchone()
            if row is None:
                raise Issue("integrity")
            files = [File.model_validate(f) for f in json.loads(row["files"])]
            expected = db.execute("SELECT sources FROM source_hashes WHERE id=?", (dataset,)).fetchone()
            if not expected or fingerprint(files) != json.loads(expected["sources"]):
                raise Issue("integrity")
            return files, bool(row["demo"])

    def lineage(self, key: str, number: int) -> list[Json]:
        chain: list[Json] = []
        with closing(self.connect()) as db:
            while number:
                row = db.execute(
                    """SELECT v.parent,v.dataset,v.result,a.command,s.sources
                    FROM versions v JOIN source_hashes s ON s.id=v.dataset
                    LEFT JOIN actions a ON a.chat=v.chat AND a.num=v.num
                    WHERE v.chat=? AND v.num=?""",
                    (key, number),
                ).fetchone()
                if row is None or not 0 <= row["parent"] < number:
                    raise Issue("integrity")
                chain.append(
                    {
                        "version": number,
                        "parent": row["parent"],
                        "dataset": row["dataset"],
                        "command": row["command"] or "legacy",
                        "params": json.loads(row["result"])["query"],
                        "sources": json.loads(row["sources"]),
                    }
                )
                number = row["parent"]
        return chain[::-1]

    def redo_target(self, key: str) -> int:
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT num FROM redo WHERE chat=? ORDER BY seq DESC LIMIT 1", (key,)
            ).fetchone()
            if not row:
                raise Issue("redo")
            return int(row["num"])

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
        redo: bool = False,
        command: str = "gis.near",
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
                db.execute(
                    "INSERT INTO source_hashes VALUES(?,?)", (dataset, encode(fingerprint(files)))
                )
            if redo:
                target = db.execute(
                    "DELETE FROM redo WHERE seq=(SELECT max(seq) FROM redo WHERE chat=?) RETURNING num",
                    (key,),
                ).fetchone()
                if not target:
                    raise Issue("redo")
                head = target["num"]
                entry["version"] = head
            if undo:
                db.execute("INSERT INTO redo(chat,num) VALUES(?,?)", (key, head))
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
                db.execute("INSERT INTO actions VALUES(?,?,?)", (key, number, command))
                db.execute("DELETE FROM redo WHERE chat=?", (key,))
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
