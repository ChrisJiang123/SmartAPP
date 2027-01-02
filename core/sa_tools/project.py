"""SQLite commits a complete immutable revision and its conversation in one transaction."""

import base64
import hashlib
import json
import sqlite3
import time
from collections.abc import Collection, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from sa_data.csv_points import convert, decode_table, pair_reading
from sa_data.encoded import binary
from sa_data.result_archive import canonical
from sa_data.shp import normalize
from sa_spec import zh
from sa_spec.models import File, Issue, Json, is_utm
from sa_spec.provenance import resolved_params, verify_origins, version_turns

from sa_tools.chat_search import conversation_hit, folded
from sa_tools.index_record import early_index_title
from sa_tools.layer_links import (
    check_download,
    check_layer,
    check_payload,
    layer_receipts,
    lookup_changed,
    lookup_stamp,
    result_stamp,
    review_exports,
    store_blob,
    version_stamp,
)
from sa_tools.raster_source import RevisionSource
from sa_tools.snapshot import previous_project
from sa_tools.stored_json import read_record


def encode(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def fingerprint(files: list[File]) -> list[Json]:
    sources = []
    for file in files:
        if Path(file.name).suffix.lower() in {
            ".shp",
            ".dbf",
            ".shx",
            ".prj",
            ".cpg",
            ".csv",
            ".tif",
            ".tiff",
            ".gpkg",
        }:
            try:
                data = binary(file.content)
            except ValueError as exc:
                raise Issue("parts") from exc
        else:
            data = file.content.encode("utf-8")
        sources.append(
            {
                "name": file.name,
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
                **file.model_dump(
                    include={
                        "codec",
                        "source_epsg",
                        "xy_order",
                        "site_key",
                        "site_east",
                        "site_north",
                        "height_datum",
                        "archive",
                        "gpkg_layer",
                        "gpkg_id",
                    },
                    exclude_none=True,
                ),
            }
        )
    return sources


@dataclass(frozen=True)
class InputWrite:
    dataset: str
    digest: bytes
    sources: str
    demo: bool

    @staticmethod
    def insert(db: sqlite3.Connection, files: list[File], demo: bool) -> "InputWrite":
        dataset = uuid4().hex
        text = encode([f.model_dump() for f in files])
        sources = encode(fingerprint(files))
        db.execute("INSERT INTO inputs VALUES(?,?,?)", (dataset, text, demo))
        db.execute("INSERT INTO source_hashes VALUES(?,?)", (dataset, sources))
        digest = hashlib.sha256()
        codec = db.execute("PRAGMA encoding").fetchone()[0]
        for start in range(0, len(text), 1024 * 1024):
            digest.update(text[start : start + 1024 * 1024].encode(codec))
        return InputWrite(dataset, digest.digest(), sources, demo)

    def verify(self, db: sqlite3.Connection) -> None:
        row = db.execute(
            """SELECT i.rowid, i.demo, s.sources FROM inputs i JOIN source_hashes s ON i.id=s.id
            WHERE i.id=? AND typeof(i.files)='text'""",
            (self.dataset,),
        ).fetchone()
        if row is None or row[1] != int(self.demo) or row[2] != self.sources:
            raise Issue("integrity")
        # Recheck the bytes in the database's own encoding without
        # materializing the attachments or parsing the source documents twice.
        digest = hashlib.sha256()
        with db.blobopen("inputs", "files", row[0], readonly=True) as value:
            while block := value.read(1024 * 1024):
                digest.update(block)
        if digest.digest() != self.digest:
            raise Issue("integrity")


class ChatWriteError(Issue):
    """A failed transaction must not start another write to the same database."""


class ChatReadError(Issue):
    """A saved transcript or result cannot be read unambiguously."""


def saved_object(raw: str) -> object:
    try:
        return read_record(raw)
    except (ValueError, TypeError, RecursionError) as exc:
        raise ChatReadError("integrity") from exc


def saved_turns(raw: str) -> list[Json]:
    turns = saved_object(raw)
    if not isinstance(turns, list) or any(not isinstance(turn, dict) for turn in turns):
        raise ChatReadError("integrity")
    return turns


def visible_turns(key: str, raw: str) -> list[Json]:
    entries = saved_turns(raw)
    # Verify only the in-memory view. A per-turn receipt belongs to
    # the project, never to an answer returned to a client.
    for turn, entry in enumerate(entries, 1):
        if lookup_changed(key, turn, entry):
            entry.pop("pointLookup", None)
            entry.pop("parcelLookup", None)
            entry.update(answer=zh.ERRORS["lookup_changed"], notices=[])
        entry.pop("lookupStamp", None)
    return entries


def saved_result(raw: str) -> Json:
    result = saved_object(raw)
    if not isinstance(result, dict):
        raise ChatReadError("integrity")
    return result


def stored_files(raw: str) -> list[File]:
    # SQLite and ordinary JSON decoders can disagree about repeated keys.
    # Validate each record including nested ZIP references before using it.
    try:
        values = read_record(raw)
        if not isinstance(values, list) or not values:
            raise Issue("integrity")
        return [File.model_validate(value) for value in values]
    except (ValueError, TypeError, RecursionError) as exc:
        raise Issue("integrity") from exc


def match_sources(files: list[File], raw: str) -> list[Json]:
    try:
        saved = read_record(raw)
        sources = fingerprint(files)
        if canonical(sources) != canonical(saved):
            raise Issue("integrity")
        return sources
    except (ValueError, TypeError, RecursionError) as exc:
        raise Issue("integrity") from exc


def interrupted_projection(db: sqlite3.Connection, dataset: str, result: Json) -> bool:
    """Only reopen source geometries for the specific pair of projections at risk."""
    if result.get("analysis") != "buffer":
        return False
    from sa_data.parcels import review_pacific_edges, saved_pacific_pair

    grids = saved_pacific_pair(result)
    if grids is None:
        return False
    files, _ = checked_inputs(db, dataset)
    return review_pacific_edges(files, *grids)


def revision_source(db: sqlite3.Connection, dataset: str) -> RevisionSource:
    # Only an early drawing without a result receipt needs its original
    # parcels. Do not decode the images on every ordinary preview.
    return RevisionSource(db, lambda: checked_inputs(db, dataset)[0])


def checked_sources(db: sqlite3.Connection, dataset: str) -> list[Json]:
    return checked_inputs(db, dataset)[1]


def checked_inputs(db: sqlite3.Connection, dataset: str) -> tuple[list[File], list[Json]]:
    data = db.execute(
        """SELECT i.files,s.sources FROM inputs i JOIN source_hashes s ON i.id=s.id
           WHERE i.id=?""",
        (dataset,),
    ).fetchone()
    if data is None:
        raise Issue("integrity")
    files = stored_files(data["files"])
    return files, match_sources(files, data["sources"])


def shape_sources(
    db: sqlite3.Connection, dataset: str, result: Json, sources: list[Json], cache: dict[str, list[Json]]
) -> list[Json]:
    if "shapeReadings" not in result:
        return sources
    key = encode([dataset, "shp"])
    if key not in cache:
        rows = db.execute(
            """SELECT j.value FROM inputs AS i,json_each(i.files) AS j
            WHERE i.id=? AND lower(substr(json_extract(j.value,'$.name'),-4)) IN ('.shp','.shx','.dbf','.prj','.cpg')
            ORDER BY j.key""",
            (dataset,),
        )
        shapes = [File.model_validate_json(row[0]) for row in rows]
        records: list[Json] = []
        try:
            normalize(shapes, readings=records)
        except Issue as exc:
            raise Issue("integrity") from exc
        cache[key] = records
    records = cache[key]
    if not records or json.dumps(records, sort_keys=True) != json.dumps(
        result["shapeReadings"], sort_keys=True
    ):
        raise Issue("integrity")
    grouped = {record["name"]: record for record in records}
    return [s | {"shapeReading": grouped[s["name"]]} if s["name"] in grouped else s for s in sources]


def pair_sources(
    db: sqlite3.Connection, dataset: str, result: Json, sources: list[Json], cache: dict[str, list[Json]]
) -> list[Json]:
    if (
        result.get("analysis") != "survey"
        or len(sources) != 1
        or "pointReadings" in result
        or "pointDigests" in result
        or "shapeReadings" in result
    ):
        raise Issue("integrity")
    key = encode([dataset, "pair"])
    if key not in cache:
        row = db.execute("SELECT files FROM inputs WHERE id=?", (dataset,)).fetchone()
        if row is None:
            raise Issue("integrity")
        (file,) = stored_files(row[0])
        if not file.name.lower().endswith(".csv"):
            raise Issue("integrity")
        try:
            cache[key] = [pair_reading(file, decode_table(file))]
        except Issue as exc:
            raise Issue("integrity") from exc
    (reading,) = cache[key]
    if canonical(result["pairReading"]) != canonical(reading):
        raise Issue("integrity")
    return [sources[0] | {"pairReading": reading}]


def with_readings(
    db: sqlite3.Connection, dataset: str, result: Json, sources: list[Json], cache: dict[str, list[Json]]
) -> list[Json]:
    if "pairReading" in result:
        return pair_sources(db, dataset, result, sources, cache)
    sources = shape_sources(db, dataset, result, sources, cache)
    if "pointReadings" not in result:
        if "pointDigests" in result:
            raise Issue("integrity")
        return sources
    source = result["query"].get("source") if result.get("analysis") == "buffer" else None
    cache_key = encode([dataset, source])
    digest_key = encode([dataset, source, "digests"])
    if cache_key not in cache:
        digests: list[Json] = []
        records: list[Json] = []
        rows = db.execute(
            """SELECT j.value FROM inputs AS i,json_each(i.files) AS j
            WHERE i.id=? AND lower(substr(json_extract(j.value,'$.name'),-4))='.csv'
            ORDER BY j.key""",
            (dataset,),
        )
        for row in rows:
            file = File.model_validate_json(row[0])
            if source and file.source_epsg is None:
                file = file.model_copy(update={"source_epsg": source})
            try:
                convert(file, allow_site=True, readings=records, digests=digests)
            except Issue as exc:
                raise Issue("integrity") from exc
        cache[cache_key] = records
        cache[digest_key] = digests
    records = cache[cache_key]
    if not records or json.dumps(records, sort_keys=True) != json.dumps(
        result["pointReadings"], sort_keys=True
    ):
        raise Issue("integrity")
    # Older versions have a source hash and column selection only.
    if "pointDigests" in result:
        digests = cache[digest_key]
        if json.dumps(digests, sort_keys=True) != json.dumps(result["pointDigests"], sort_keys=True):
            raise Issue("integrity")
        verified = {item["name"]: item for item in digests}
        sources = [
            s | {"pointDigest": verified[s["name"]]} if s["name"] in verified else s for s in sources
        ]
    by_name = {item["name"]: item for item in records}
    return [s | {"reading": by_name[s["name"]]} if s["name"] in by_name else s for s in sources]


def _command(result: Json) -> str:
    params = result["query"]
    match result.get("analysis"):
        case "projection":
            if "central" in params:
                return "crs.custom"
            if "meridian" in params:
                return "crs.project"
            if result["crs"] == 4490:
                return "crs.geographic"
            if is_utm(result["crs"]) or is_utm(result.get("sourceCrs", 0)):
                return "crs.utm"
            if result["crs"] == result.get("sourceCrs") == 4326:
                # A return uses the original geographic input. Earlier projects
                # only distinguished the two routes by the Web Mercator notice.
                route = result.get("returnCommand")
                if route is None:
                    return "crs.web" if zh.WEB_NOTE in result.get("notices", []) else "crs.utm"
                if route not in ("crs.web", "crs.utm"):
                    raise Issue("integrity")
                return str(route)
            if result["crs"] in (3857, 4326):
                return "crs.web"
        case "survey":
            return "survey.helmert" if "variant" in params else "survey.fit"
        case "buffer":
            return "gis.buffer"
        case "near":
            return "gis.near"
        case "change":
            return "rs.zonal" if "zonal" in result else "rs.change"
        case "ndvi":
            return "rs.ndvi"
    raise Issue("integrity")


def _unchanged(result: Json) -> str:
    # Old projects without parameter records can still be renamed.
    body = {k: v for k, v in result.items() if k not in {"query", "origins"}}
    body["query"] = {k: v for k, v in result["query"].items() if k != "title" and v is not None}
    return json.dumps(body, sort_keys=True, ensure_ascii=False, allow_nan=False)


def verify_action(
    db: sqlite3.Connection, chat: str, row: sqlite3.Row, result: Json, receipts: Collection[int]
) -> None:
    cmd = row["command"]
    if cmd is None:
        # Versions before action recording remain readable and marked as legacy.
        return
    if not isinstance(result, dict) or not isinstance(result.get("query"), dict):
        raise Issue("integrity")
    if cmd != "map.rename":
        if cmd != _command(result):
            raise Issue("integrity")
        return
    unstamped = row["num"] not in receipts and row["parent"] not in receipts
    verify_rename(db, chat, row["parent"], row["dataset"], result, unstamped=unstamped)


def verify_rename(
    db: sqlite3.Connection,
    chat: str,
    number: int,
    dataset: str,
    result: Json,
    entries: str | None = None,
    *,
    unstamped: bool = False,
) -> None:
    parent = db.execute(
        "SELECT dataset,result FROM versions WHERE chat=? AND num=?", (chat, number)
    ).fetchone()
    if not parent or parent["dataset"] != dataset or not isinstance(result.get("query"), dict):
        raise Issue("integrity")
    # Audit already checks layers throughout a chain. A write must recheck its source
    # under the same transaction before it can bind another copy of those values.
    if entries is not None:
        check_download(entries, number, dataset, parent["result"], revision_source(db, dataset))
    previous = read_record(parent["result"])
    if not isinstance(previous, dict) or not isinstance(previous.get("query"), dict):
        raise Issue("integrity")
    if entries is None and unstamped and early_index_title(previous, result):
        previous = {**previous, "query": {**previous["query"], "named_pair": False}}
    if _unchanged(previous) != _unchanged(result):
        raise Issue("integrity")
    if "origins" in previous:
        # Changing a title must not move any other value to a different message or source.
        for item in (result, previous):
            if not isinstance(item.get("origins"), dict):
                raise Issue("integrity")
        before = {k: v for k, v in previous["origins"].items() if k != "title"}
        after = {k: v for k, v in result["origins"].items() if k != "title"}
        if before != after:
            raise Issue("integrity")
    if entries is not None:
        review_exports(db, previous, set(), set())


def record_identity(path: Path) -> tuple[int, int]:
    """A deletion review cannot carry over to a new file at the same path."""
    try:
        info = path.stat()
        if (
            not info.st_ino
            or info.st_nlink != 1
            or not path.is_file()
            or path.is_symlink()
            or path.parent.is_symlink()
            or path.parent.is_junction()
        ):
            raise Issue("records_changed")
        return info.st_dev, info.st_ino
    except OSError as exc:
        raise Issue("records_changed") from exc


@dataclass(frozen=True)
class ProjectRef:
    path: Path
    chat: str
    confirmed_revision: str | None = None
    retention_days: int | None = None
    reviewed_file: tuple[int, int] | None = None
    buffer_draft: Json | None = None

    def checked_version(self, number: int | None) -> tuple[int, Json, list[File]]:
        # Keep the history, version and original inputs in the same read transaction.
        try:
            uri = self.path.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=10)) as db:
                db.row_factory = sqlite3.Row
                db.execute("BEGIN")
                record = self._trace(db, number)[-1]
                n = int(record["version"])
                row = db.execute(
                    """SELECT v.result,i.files FROM versions v JOIN inputs i ON i.id=v.dataset
                    WHERE v.chat=? AND v.num=?""",
                    (self.chat, n),
                ).fetchone()
                if row is None:
                    raise Issue("integrity")
                result = read_record(row["result"])
                return (
                    n,
                    result,
                    stored_files(row["files"]),
                )
        except Issue:
            raise
        except (sqlite3.Error, OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
            raise Issue("integrity") from exc

    def trace(self, number: int | None) -> list[Json]:
        try:
            uri = self.path.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=10)) as db:
                db.row_factory = sqlite3.Row
                db.execute("BEGIN")
                return self._trace(db, number)
        except Issue:
            raise
        except (sqlite3.Error, OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
            raise Issue("integrity") from exc

    def check_restore(self, db: sqlite3.Connection, number: int, *, parent: int | None) -> None:
        # Check the destination within the transaction that moves the head. A broken
        # later version must not prevent returning to an intact earlier one.
        try:
            if type(number) is not int or number <= 0:
                raise Issue("integrity")
            target = self._trace(db, number, single=True)[0]
            if parent is not None and target["parent"] != parent:
                raise Issue("integrity")
        except (
            sqlite3.Error,
            OSError,
            ValueError,
            KeyError,
            TypeError,
            OverflowError,
            RecursionError,
        ) as exc:
            raise Issue("integrity") from exc

    def _trace(self, db: sqlite3.Connection, number: int | None, *, single: bool = False) -> list[Json]:
        chat = db.execute("SELECT head,entries FROM chats WHERE id=?", (self.chat,)).fetchone()
        if chat is None:
            raise Issue("version_missing")
        n: int = chat["head"] if number is None else number
        if n <= 0:
            raise Issue("version_missing")
        entries = read_record(chat["entries"])
        receipts = layer_receipts(entries)
        turns = version_turns(entries)
        verified: dict[str, list[Json]] = {}
        readings: dict[str, list[Json]] = {}
        chain: list[Json] = []
        rasters: set[str] = set()
        vectors: set[str] = set()
        while n:
            row = db.execute(
                """SELECT v.num,v.parent,v.dataset,v.result,a.command
                FROM versions v LEFT JOIN actions a ON a.chat=v.chat AND a.num=v.num
                WHERE v.chat=? AND v.num=?""",
                (self.chat, n),
            ).fetchone()
            if row is None and not chain:
                raise Issue("version_missing")
            if row is None or not 0 <= row["parent"] < n:
                raise Issue("integrity")
            dataset = row["dataset"]
            if dataset not in verified:
                verified[dataset] = checked_sources(db, dataset)
            result = read_record(row["result"])
            verify_action(db, self.chat, row, result, receipts)
            check_layer(receipts, n, dataset, result, revision_source(db, dataset))
            review_exports(db, result, rasters, vectors)
            if "origins" in result:
                verify_origins(
                    result["origins"], resolved_params(result), entries, through=turns.get(n, 0)
                )
            chain.append(
                {
                    "version": n,
                    "parent": row["parent"],
                    "dataset": dataset,
                    "command": row["command"] or "legacy",
                    "params": result["query"],
                    **({"origins": result["origins"]} if "origins" in result else {}),
                    "sources": with_readings(db, dataset, result, verified[dataset], readings),
                    "crs": result["crs"],
                    **({"customWkt": result["customWkt"]} if "customWkt" in result else {}),
                    "sourceCrs": result.get("sourceCrs"),
                    "demo": result.get("demo", False),
                    **({"siteExample": True} if result.get("siteExample") else {}),
                    **({"parcelExample": True} if result.get("parcelExample") else {}),
                    **({"sampleScenes": result["sampleScenes"]} if result.get("sampleScenes") else {}),
                }
            )
            if single:
                break
            n = row["parent"]
        return chain[::-1]


@dataclass(frozen=True)
class ChatPosition:
    # Entries are append-only. Counting them also detects undo followed by
    # redo and questions which change the pending input without a new result.
    turns: int
    version: int
    pending: str | None

    @classmethod
    def from_state(cls, state: Json) -> "ChatPosition":
        current = state["current"]
        return cls(len(state["entries"]), current["version"] if current else 0, state["pending"])


class Project:
    def __init__(self, path: Path, *, legacy: Path | None = None) -> None:
        path.mkdir(parents=True, exist_ok=True)
        self.path = path / "project.db"
        for child in ("data", "deliverables", "agents"):
            (path / child).mkdir(exist_ok=True)
        if not self.path.exists() and legacy is not None and legacy.is_file():
            # Prepare all schema and data changes in isolation. A failed import
            # must not prevent the next application start from trying again.
            with TemporaryDirectory(dir=path, prefix="upgrade-") as scratch:
                temp = Path(scratch) / "project.db"
                try:
                    previous_project(legacy, temp)
                    self._initialize(temp, imported=True)
                except (sqlite3.DatabaseError, TypeError, ValueError, KeyError) as exc:
                    raise Issue("integrity") from exc
                temp.rename(self.path)
        else:
            self._initialize(self.path)

    @staticmethod
    def _initialize(path: Path, *, imported: bool = False) -> None:
        with closing(sqlite3.connect(path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            # Before 0.0.3 these three tables made up the entire project. Later
            # versions write every input and its reference in one transaction.
            existing = {
                row[0]
                for row in db.execute(
                    "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            }
            Project.schema(db)
            if existing == {"chats", "inputs", "versions"}:
                Project._fill_sources(db)
            elif imported:
                # Check the isolated copy before publishing it. On ordinary
                # opens keep intact chats accessible and check each batch on use.
                for row in db.execute("SELECT id FROM inputs"):
                    checked_sources(db, row["id"])

    @staticmethod
    def schema(db: sqlite3.Connection) -> None:
        db.executescript("""
            PRAGMA journal_mode=WAL;
            BEGIN;
            CREATE TABLE IF NOT EXISTS chats(
                id TEXT PRIMARY KEY, label TEXT, touched INTEGER, head INTEGER DEFAULT 0,
                pending TEXT, entries TEXT DEFAULT '[]');
            CREATE TABLE IF NOT EXISTS inputs(id TEXT PRIMARY KEY, files TEXT, demo INTEGER);
            CREATE TABLE IF NOT EXISTS source_hashes(id TEXT PRIMARY KEY,sources TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS actions(chat TEXT,num INTEGER,command TEXT,PRIMARY KEY(chat,num));
            CREATE TABLE IF NOT EXISTS vector_exports(sha256 TEXT PRIMARY KEY,content BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS rasters(sha256 TEXT PRIMARY KEY,content BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS redo(seq INTEGER PRIMARY KEY,chat TEXT,num INTEGER);
            CREATE TABLE IF NOT EXISTS versions(
                chat TEXT, num INTEGER, parent INTEGER, dataset TEXT, result TEXT,
                PRIMARY KEY(chat,num));
            """)

    @staticmethod
    def _fill_sources(db: sqlite3.Connection) -> None:
        for row in db.execute(
            "SELECT id,files FROM inputs WHERE id NOT IN (SELECT id FROM source_hashes)"
        ):
            data = stored_files(row["files"])
            db.execute(
                "INSERT OR IGNORE INTO source_hashes VALUES(?,?)",
                (row["id"], encode(fingerprint(data))),
            )

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @contextmanager
    def desktop_session(self) -> Iterator[None]:
        # SQLite checkpoints and removes the WAL when the last connection
        # closes. Keep it attached between desktop requests without sharing
        # a connection across threads or holding a transaction open.
        with closing(self.connect()) as idle:
            idle.execute("PRAGMA query_only=ON")
            idle.execute("SELECT 1 FROM chats LIMIT 1").fetchall()
            yield

    def create(self) -> str:
        key = uuid4().hex
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO chats(id,label,touched) VALUES(?,?,?)", (key, "", time.time_ns()))
        return key

    def search_chats(self, text: str, *, locate: bool = False) -> Json:
        needle = folded(text).strip()
        hits: list[Json] = []
        partial = False
        if needle:
            with closing(self.connect()) as db:
                rows = db.execute(
                    "SELECT id, CASE WHEN typeof(entries)='text' THEN CAST(entries AS BLOB) END AS body "
                    "FROM chats WHERE label <> '' ORDER BY touched DESC"
                )
                for row in rows:
                    try:
                        if row["body"] is None:
                            raise ValueError
                        turns = visible_turns(row["id"], row["body"].decode("utf-8"))
                        hit = conversation_hit(turns, needle, locate=locate)
                    except (ChatReadError, ValueError):
                        partial = True
                        continue
                    if hit:
                        hits.append({"id": row["id"], **hit})
        return {"hits": hits, "partial": partial}

    def chats(self) -> list[Json]:
        with closing(self.connect()) as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT id,label,head,touched/1000000 AS updated FROM chats ORDER BY touched DESC"
                )
            ]

    def read(
        self,
        key: str,
        num: int | None = None,
        *,
        review: bool = False,
        strict_result: bool = False,
        for_turn: bool = False,
    ) -> Json:
        with closing(self.connect()) as db:
            # Keep both previews and their checks on the same snapshot. Ordinary
            # progress polling does not reread source and layer files each time.
            db.execute("BEGIN")
            row = db.execute("SELECT * FROM chats WHERE id=?", (key,)).fetchone()
            if row is None:
                raise KeyError(key)
            head = row["head"] if num is None else num
            entries = visible_turns(key, row["entries"])
            if strict_result and (type(head) is not int or head < 0):
                raise ChatReadError("integrity")

            view_warning = ""

            def legacy_index_head(data: Json, n: int) -> bool:
                # Early index layers have a separate grid in their TIFF. Let
                # check_layer reject a missing code like a conflicting one,
                # keeping undo available without inferring a replacement.
                if n != head or data.get("analysis") != "ndvi":
                    return False
                try:
                    receipt = layer_receipts(entries).get(n)
                except Issue:
                    return False
                return receipt is None or receipt.record is None

            def result(n: int) -> Json | None:
                nonlocal view_warning
                v = db.execute("SELECT * FROM versions WHERE chat=? AND num=?", (key, n)).fetchone()
                if v is None:
                    return None
                if review:
                    ProjectRef(self.path, key).check_restore(db, n, parent=None)
                # The live view also checks the recorded measurements. It does
                # not need to reopen large source and layer files on every poll.
                if strict_result:
                    data = saved_result(v["result"])
                    if (
                        not isinstance(data.get("query"), dict)
                        or ("crs" not in data and not legacy_index_head(data, n))
                        or type(v["parent"]) is not int
                        or not 0 <= v["parent"] < n
                    ):
                        raise ChatReadError("integrity")
                    # Display uses only the identity assigned by the database.
                    if data.keys() & {"version", "parent", "dataset"}:
                        if n != head:
                            raise ChatReadError("integrity")
                        view_warning = zh.LIVE_IDENTITY
                        for field in ("version", "parent", "dataset"):
                            data.pop(field, None)
                    try:
                        receipts = layer_receipts(entries)
                        if n not in receipts and data.get("analysis") == "ndvi":
                            # The original image records band IDs but cannot say
                            # whether a renamed version changed the selection rule.
                            action = db.execute(
                                "SELECT command FROM actions WHERE chat=? AND num=?", (key, n)
                            ).fetchone()
                            if action and action["command"] == "map.rename":
                                verify_rename(
                                    db,
                                    key,
                                    v["parent"],
                                    v["dataset"],
                                    data,
                                    unstamped=v["parent"] not in receipts,
                                )
                        check_layer(
                            receipts,
                            n,
                            v["dataset"],
                            data,
                            revision_source(db, v["dataset"]),
                        )
                    except (ValueError, TypeError, RecursionError) as exc:
                        if n != head:
                            raise ChatReadError("integrity") from exc
                        view_warning = zh.LIVE_UNAVAILABLE
                        return {"version": n, "parent": v["parent"], "unavailable": True}
                else:
                    # Local history operations can still move away from a damaged revision.
                    data = saved_result(v["result"]) if review else json.loads(v["result"])
                # Re-open only the specific projection pairs, for the visible map
                # and its compatible comparison. The planner still needs the real
                # inputs to audit, correct or undo a historical calculation.
                if (
                    (strict_result or review)
                    and not for_turn
                    and (
                        n == head
                        or (
                            current
                            and current["dataset"] == v["dataset"]
                            and current["crs"] == data["crs"]
                        )
                    )
                ):
                    try:
                        blocked = interrupted_projection(db, v["dataset"], data)
                    except Issue as exc:
                        raise ChatReadError("integrity") from exc
                    if blocked:
                        if n != head:
                            return None
                        view_warning = zh.PACIFIC_PREVIEW.format(version=n)
                        return {"version": n, "parent": v["parent"], "unavailable": True}
                return {**data, "version": n, "parent": v["parent"], "dataset": v["dataset"]}

            current = result(head) if head else None
            if strict_result and head and current is None:
                raise ChatReadError("integrity")
            parent = None
            warning = False
            if current and not current.get("unavailable") and current["parent"]:
                try:
                    parent = result(current["parent"])
                    warning = (review or strict_result) and parent is None
                except ChatReadError:
                    warning = True
                except Issue:
                    if not review:
                        raise
                    warning = True
            return {
                "id": key,
                **({"warning": zh.PREVIEW_COMPARE} if review and warning else {}),
                **(
                    {"viewWarning": view_warning or zh.PREVIEW_COMPARE}
                    if view_warning or (strict_result and warning)
                    else {}
                ),
                "entries": entries,
                "pending": row["pending"],
                "current": current,
                "before": parent
                if current
                and parent
                and current["dataset"] == parent["dataset"]
                and current["crs"] == parent["crs"]
                and current.get("customWkt") == parent.get("customWkt")
                else None,
            }

    def files(self, dataset: str) -> tuple[list[File], bool]:
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM inputs WHERE id=?", (dataset,)).fetchone()
            if row is None:
                raise Issue("integrity")
            files = stored_files(row["files"])
            expected = db.execute("SELECT sources FROM source_hashes WHERE id=?", (dataset,)).fetchone()
            if not expected:
                raise Issue("integrity")
            match_sources(files, expected["sources"])
            return files, bool(row["demo"])

    def lineage(self, key: str, number: int) -> list[Json]:
        return ProjectRef(self.path, key).trace(number)

    def uncovered(self, key: str, version: int) -> bytes:
        return self.vector_file(key, version, coverage=False)

    def vector_file(self, key: str, version: int, *, coverage: bool) -> bytes:
        return self._layer_file(key, version, "buffer", coverage)

    def raster(self, key: str, version: int, *, archive: bool = False) -> bytes:
        return self._layer_file(key, version, "change" if archive else "ndvi")

    def _layer_file(self, key: str, version: int, analysis: str, coverage: bool = False) -> bytes:
        with closing(self.connect()) as db:
            # Keep the selected version, its inputs and the actual payload
            # together even if another window changes the project.
            db.execute("BEGIN")
            row = db.execute(
                "SELECT result,dataset FROM versions WHERE chat=? AND num=?",
                (key, version),
            ).fetchone()
            if row is None:
                raise KeyError(version)
            # Apply the same single-version checks as a history preview. This
            # also verifies the file digest before loading a possibly large BLOB.
            ProjectRef(self.path, key).check_restore(db, version, parent=None)
            result = saved_result(row["result"])
            if result.get("analysis") != analysis:
                raise KeyError(version)
            if analysis == "buffer":
                if bool(result["query"].get("export_coverage")) != coverage:
                    raise KeyError(version)
                if "gpkgId" not in result and not (coverage or result["query"].get("export_uncovered")):
                    raise KeyError(version)
                if interrupted_projection(db, row["dataset"], result):
                    raise Issue("crs")
                table, digest = "vector_exports", result.get("gpkgId")
            else:
                table, digest = "rasters", result.get("rasterId")
            if not isinstance(digest, str):
                raise Issue("integrity")
            layer = db.execute(
                f"SELECT content FROM {table} WHERE sha256=? AND typeof(content)='blob'", (digest,)
            ).fetchone()
            if layer is None:
                raise Issue("integrity")
            return bytes(layer["content"])

    def redo_target(self, key: str) -> int:
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT num FROM redo WHERE chat=? ORDER BY seq DESC LIMIT 1", (key,)
            ).fetchone()
            if not row:
                raise Issue("redo")
            return int(row["num"])

    @contextmanager
    def _save_transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            with closing(self.connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                yield db
        except sqlite3.Error as exc:
            raise ChatWriteError("write_failed") from exc

    def save(
        self,
        key: str,
        entry: Json,
        *,
        expected: ChatPosition,
        files: list[File] | None = None,
        demo: bool = False,
        pending: bool = False,
        output: Json | None = None,
        undo: bool = False,
        redo: bool = False,
        command: str = "gis.near",
    ) -> None:
        with self._save_transaction() as db:
            row = db.execute("SELECT * FROM chats WHERE id=?", (key,)).fetchone()
            if row is None:
                raise Issue("chat_changed")
            entries = saved_turns(row["entries"])
            head = row["head"]
            dataset = row["pending"]
            if expected != ChatPosition(len(entries), head, dataset):
                raise Issue("chat_changed")

            def redo_numbers() -> list[int]:
                return [
                    item[0]
                    for item in db.execute("SELECT num FROM redo WHERE chat=? ORDER BY seq", (key,))
                ]

            queue = redo_numbers()
            batch = InputWrite.insert(db, files, demo) if files else None
            if batch is not None:
                dataset = batch.dataset
            if redo:
                target = db.execute(
                    "DELETE FROM redo WHERE seq=(SELECT max(seq) FROM redo WHERE chat=?) RETURNING num",
                    (key,),
                ).fetchone()
                if not target:
                    raise Issue("redo")
                if not queue or queue.pop() != target["num"]:
                    raise Issue("integrity")
                ProjectRef(self.path, key).check_restore(db, target["num"], parent=head)
                head = target["num"]
                entry["version"] = head
            if undo:
                queue.append(head)
                db.execute("INSERT INTO redo(chat,num) VALUES(?,?)", (key, head))
                previous = db.execute(
                    "SELECT parent FROM versions WHERE chat=? AND num=?", (key, head)
                ).fetchone()
                if (
                    previous is None
                    or type(previous["parent"]) is not int
                    or not 0 <= previous["parent"] < head
                ):
                    raise Issue("integrity")
                head = previous["parent"]
                if head:
                    ProjectRef(self.path, key).check_restore(db, head, parent=None)
                entry["version"] = head
            revision: tuple[object, ...] | None = None
            if output:
                check_payload(output)
                if "geopackage" in output:
                    output = dict(output)
                    vector = base64.b64decode(output.pop("geopackage"), validate=True)
                    output["gpkgId"] = store_blob(db, "vector_exports", vector)
                payload = "archive" if output.get("analysis") == "change" else "geotiff"
                if payload in output:
                    output = dict(output)
                    content = base64.b64decode(output.pop(payload), validate=True)
                    output["rasterId"] = store_blob(db, "rasters", content)
                if not dataset:
                    dataset = db.execute(
                        "SELECT dataset FROM versions WHERE chat=? AND num=?", (key, head)
                    ).fetchone()[0]
                if command == "map.rename":
                    verify_rename(db, key, head, dataset, output, row["entries"])
                number = db.execute(
                    "SELECT coalesce(max(num),0)+1 FROM versions WHERE chat=?", (key,)
                ).fetchone()[0]
                revision = (key, number, head, dataset, encode(output))
                db.execute("INSERT INTO versions VALUES(?,?,?,?,?)", revision)
                db.execute("INSERT INTO actions VALUES(?,?,?)", (key, number, command))
                db.execute("DELETE FROM redo WHERE chat=?", (key,))
                queue.clear()
                head = number
                entry["version"] = head
                if stamp := version_stamp(head, dataset, output):
                    entry["layerStamp"] = stamp
                if stamp or output.get("analysis") in ("near", "buffer"):
                    entry["resultStamp"] = result_stamp(head, dataset, output)
                if "bufferBundle" in entry and command == "gis.buffer":
                    entry["bufferBundle"]["version"] = head
            if "parcelLookup" in entry or "pointLookup" in entry:
                entry["lookupStamp"] = lookup_stamp(key, len(entries) + 1, entry)
            entries.append(entry)
            saved = (
                row["label"] or entry["user"][:36],
                time.time_ns(),
                head,
                dataset if pending else None,
                encode(entries),
                key,
            )
            db.execute("UPDATE chats SET label=?,touched=?,head=?,pending=?,entries=? WHERE id=?", saved)

            # Read the final state while rollback is still possible. A statement
            # count alone cannot tell whether a later write changed its values.
            chat = db.execute(
                "SELECT label,touched,head,pending,entries,id FROM chats WHERE id=?", (key,)
            ).fetchone()
            if chat is None or tuple(chat) != saved or redo_numbers() != queue:
                raise ChatReadError("integrity")
            if batch is not None:
                batch.verify(db)
            if revision is not None:
                stored = db.execute(
                    """SELECT v.chat,v.num,v.parent,v.dataset,v.result,a.command
                    FROM versions v JOIN actions a ON a.chat=v.chat AND a.num=v.num
                    WHERE v.chat=? AND v.num=?""",
                    (key, head),
                ).fetchone()
                if stored is None or tuple(stored) != (*revision, command):
                    raise Issue("integrity")
                if output and ("rasterId" in output or "gpkgId" in output):
                    review_exports(db, output, set(), set())
