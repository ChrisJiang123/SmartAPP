"""Cross-check the conversation's file receipt with the immutable version it belongs to."""

import hashlib
import json
import sqlite3
from typing import Literal

from sa_spec.models import Issue, Json


def verify_blob(db: sqlite3.Connection, table: Literal["vector_exports", "rasters"], key: str) -> None:
    # Avoid reading an entire exported raster into the conversation process.
    row = db.execute(f"SELECT rowid FROM {table} WHERE sha256=?", (key,)).fetchone()
    if not row:
        raise Issue("integrity")
    digest = hashlib.sha256()
    with db.blobopen(table, "content", row[0], readonly=True) as data:
        while block := data.read(1024 * 1024):
            digest.update(block)
    if digest.hexdigest() != key:
        raise Issue("integrity")


def store_blob(
    db: sqlite3.Connection, table: Literal["vector_exports", "rasters"], content: bytes
) -> str:
    digest = hashlib.sha256(content).hexdigest()
    saved = db.execute(
        f"INSERT INTO {table} VALUES(?,?) ON CONFLICT(sha256) DO NOTHING", (digest, content)
    )
    if saved.rowcount == 0:
        verify_blob(db, table, digest)
    return digest


def layer_stamp(number: int, dataset: str, analysis: str, digest: str, *, coverage: bool = False) -> str:
    role = "coverage" if coverage else analysis
    receipt = json.dumps([number, dataset, role, digest], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(receipt.encode("utf-8")).hexdigest()


def layer_receipts(entries: list[Json]) -> dict[int, str]:
    receipts: dict[int, str] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise Issue("integrity")
        if "layerStamp" not in entry:
            continue
        n, stamp = entry.get("version"), entry["layerStamp"]
        if (
            type(n) is not int
            or n <= 0
            or n in receipts
            or not isinstance(stamp, str)
            or len(stamp) != 64
        ):
            raise Issue("integrity")
        receipts[n] = stamp
    return receipts


def version_stamp(number: int, dataset: str, result: Json) -> str | None:
    analysis = result.get("analysis")
    digest = result.get("gpkgId") if analysis == "buffer" else result.get("rasterId")
    if not isinstance(digest, str) or analysis not in ("buffer", "ndvi", "change"):
        return None
    return layer_stamp(
        number, dataset, analysis, digest, coverage=bool(result["query"].get("export_coverage"))
    )


def check_layer(receipts: dict[int, str], number: int, dataset: str, result: Json) -> None:
    # Earlier projects contain no separate file receipt.
    if number in receipts and receipts[number] != version_stamp(number, dataset, result):
        raise Issue("integrity")


def check_download(
    entries: str, number: int, dataset: str, analysis: str, digest: str, *, coverage: bool = False
) -> None:
    try:
        receipts = layer_receipts(json.loads(entries))
    except (ValueError, TypeError, RecursionError) as exc:
        raise Issue("integrity") from exc
    if number in receipts and receipts[number] != layer_stamp(
        number, dataset, analysis, digest, coverage=coverage
    ):
        raise Issue("integrity")
