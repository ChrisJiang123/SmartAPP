"""Cross-check the conversation's file receipt with the immutable version it belongs to."""

import hashlib
import json
import sqlite3
from collections.abc import Callable
from typing import Literal, NamedTuple

from sa_spec.models import Issue, Json

from sa_tools.change_record import check_legacy_change
from sa_tools.index_record import check_legacy_index
from sa_tools.parcel_record import check_legacy_parcels
from sa_tools.projection_record import check_legacy_crs, check_projection
from sa_tools.raster_source import RevisionSource
from sa_tools.stored_json import read_record, stored_number


def verify_blob(db: sqlite3.Connection, table: Literal["vector_exports", "rasters"], key: str) -> None:
    # Avoid reading an entire exported raster into the conversation process.
    row = db.execute(
        f"SELECT rowid FROM {table} WHERE sha256=? AND typeof(content)='blob'", (key,)
    ).fetchone()
    if not row:
        raise Issue("integrity")
    digest = hashlib.sha256()
    with db.blobopen(table, "content", row[0], readonly=True) as data:
        while block := data.read(1024 * 1024):
            digest.update(block)
    if digest.hexdigest() != key:
        raise Issue("integrity")


type BlobTable = Literal["vector_exports", "rasters"]


def review_exports(
    db: sqlite3.Connection,
    result: Json,
    rasters: set[str],
    vectors: set[str],
    check: Callable[[sqlite3.Connection, BlobTable, str], None] = verify_blob,
) -> None:
    """Verify each payload once within this read transaction, even across renames."""
    is_raster = result.get("analysis") in ("ndvi", "change")
    if is_raster != ("rasterId" in result):
        raise Issue("integrity")
    if is_raster:
        digest = result["rasterId"]
        if not isinstance(digest, str):
            raise Issue("integrity")
        if digest not in rasters:
            check(db, "rasters", digest)
            rasters.add(digest)
    if (
        "gpkgId" in result
        or result["query"].get("export_uncovered")
        or result["query"].get("export_coverage")
    ):
        digest = result.get("gpkgId")
        if not isinstance(digest, str):
            raise Issue("integrity")
        if digest not in vectors:
            check(db, "vector_exports", digest)
            vectors.add(digest)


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


class Receipt(NamedTuple):
    layer: str | None
    record: str | None


def result_stamp(number: int, dataset: str, result: Json) -> str:
    # Parameter origins have their own review and are optional in older projects.
    payload = {k: v for k, v in result.items() if k != "origins"}
    if result.get("analysis") == "buffer" and "gpkgId" not in result:
        # Point table digests are optional and rechecked against the original
        # source by with_readings. Preserve all earlier file-backed stamps.
        payload.pop("pointDigests", None)
    raw = json.dumps(
        [number, dataset, payload],
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def lookup_stamp(chat: str, turn: int, entry: Json) -> str:
    # Bind the selection and its human-readable explanation to the same turn.
    # A file copy retains its chat identifier and turn order.
    payload = [entry.get(name) for name in ("user", "answer", "parcelLookup", "pointLookup", "notices")]
    raw = json.dumps(
        [chat, turn, payload], ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def lookup_changed(chat: str, turn: int, entry: Json) -> bool:
    if "lookupStamp" not in entry:
        # Legacy lookups predate receipts. Later fields must always carry a receipt.
        parcel, point = entry.get("parcelLookup"), entry.get("pointLookup")
        return (
            isinstance(parcel, dict)
            and ("segment" in parcel or "zoneMetric" in parcel or "zoneCount" in parcel)
        ) or (isinstance(point, dict) and ("coordinate" in point or "residual" in point))
    recorded = entry["lookupStamp"]
    if not isinstance(recorded, str):
        return True
    try:
        return recorded != lookup_stamp(chat, turn, entry)
    except (ValueError, TypeError, OverflowError):
        return True


def layer_receipts(entries: list[Json]) -> dict[int, Receipt]:
    receipts: dict[int, Receipt] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise Issue("integrity")
        names = entry.keys() & {"layerStamp", "resultStamp"}
        if not names:
            continue
        n = entry.get("version")
        if (
            type(n) is not int
            or n <= 0
            or n in receipts
            or any(not isinstance(entry[k], str) or len(entry[k]) != 64 for k in names)
        ):
            raise Issue("integrity")
        receipts[n] = Receipt(entry.get("layerStamp"), entry.get("resultStamp"))
    return receipts


def version_stamp(number: int, dataset: str, result: Json) -> str | None:
    analysis = result.get("analysis")
    digest = result.get("gpkgId") if analysis == "buffer" else result.get("rasterId")
    if not isinstance(digest, str) or analysis not in ("buffer", "ndvi", "change"):
        return None
    return layer_stamp(
        number, dataset, analysis, digest, coverage=bool(result["query"].get("export_coverage"))
    )


def _survey_columns(result: Json) -> None:
    query, stats, rows = result.get("query"), result.get("stats"), result.get("rows")
    if (
        not isinstance(query, dict)
        or not isinstance(stats, dict)
        or not isinstance(rows, list)
        or not rows
    ):
        raise Issue("integrity")
    spatial = query.get("variant") is not None
    # Some early spatial tables have no hull classification. It may be
    # absent for the whole table, never for just part of a column.
    classified = "spaceOutside" in stats
    if classified and not spatial:
        raise Issue("integrity")
    positions = {"inside": 0, "boundary": 0, "outside": 0}
    names: set[str] = set()
    sources: set[tuple[float, float]] = set()
    controls = flat = outside = 0
    height = farthest = length = 0.0
    for row in rows:
        if (
            not isinstance(row, dict)
            or ("spatial" in row) != spatial
            or ("spacePosition" in row) != classified
        ):
            raise Issue("integrity")
        name = row.get("id")
        if (
            not isinstance(name, str)
            or not name
            or name.strip() != name
            or not name.isprintable()
            or name in names
        ):
            raise Issue("integrity")
        names.add(name)
        source = (stored_number(row, "east"), stored_number(row, "north"))
        if source in sources:
            raise Issue("integrity")
        sources.add(source)
        for axis in ("deltaE", "deltaN", "deltaH"):
            stored_number(row, axis)
        distance = stored_number(row, "outsideM")
        if distance < 0 or stored_number(row, "horizontal") < 0:
            raise Issue("integrity")
        if spatial and stored_number(row, "spatial") < 0:
            raise Issue("integrity")
        position = row.get("position")
        if (position == "outside") != (distance > 0):
            raise Issue("integrity")
        if row.get("role") == "control":
            if position != "control" or (classified and row["spacePosition"] != "control"):
                raise Issue("integrity")
            controls += 1
            continue
        if row.get("role") != "check" or not isinstance(position, str) or position not in positions:
            raise Issue("integrity")
        positions[position] += 1
        farthest = max(farthest, distance)
        height = max(height, abs(row["deltaH"]))
        if spatial:
            length = max(length, row["spatial"])
        if classified:
            location = row["spacePosition"]
            if location not in ("inside", "boundary", "outside", "flat"):
                raise Issue("integrity")
            flat += location == "flat"
            outside += location == "outside"

    # Some versions predate the peak summary. Review the values when
    # present. Horizontal scalar lengths may differ from vector reductions
    # in the final digit, so do not compare those two for equality.
    direct = {"maxOutside": farthest, "maxCheckHeight": height}
    if spatial:
        direct["maxCheckSpatial"] = length
    elif stats.keys() & {"controlSpatial", "checkSpatial", "maxCheckSpatial"}:
        raise Issue("integrity")
    if any(key in stats and stored_number(stats, key) != expected for key, expected in direct.items()):
        raise Issue("integrity")
    for measure in (
        "maxCheckHorizontal",
        "controlHeight",
        "checkHeight",
        "controlRmse",
        "checkRmse",
        "controlSpatial",
        "checkSpatial",
    ):
        if measure in stats and stored_number(stats, measure) < 0:
            raise Issue("integrity")

    checks = len(rows) - controls
    totals = {"controls": controls, "checks": checks, "outside": positions["outside"]}
    # Older plane fits omit the optional hull summary.
    for key in ("inside", "boundary"):
        if key in stats or stats.get("hullArea") is not None:
            totals[key] = positions[key]
    if classified:
        if flat:
            # No volume can be defined for any of the check points.
            if flat != checks or stats["spaceOutside"] is not None:
                raise Issue("integrity")
        else:
            totals["spaceOutside"] = outside
    if any(type(stats.get(key)) is not int or stats[key] != value for key, value in totals.items()):
        raise Issue("integrity")


def check_payload(result: Json) -> None:
    # These belong to the revision row even for older records without a receipt.
    if result.keys() & {"version", "parent", "dataset"}:
        raise Issue("integrity")
    if result.get("analysis") == "survey":
        _survey_columns(result)
    elif result.get("analysis") == "projection":
        check_projection(result)


def check_layer(
    receipts: dict[int, Receipt], number: int, dataset: str, result: Json, source: RevisionSource
) -> None:
    check_payload(result)
    receipt = receipts.get(number)
    if receipt is None or receipt.record is None:
        if result.get("analysis") == "projection":
            check_legacy_crs(result)
        elif result.get("analysis") in ("near", "buffer"):
            check_legacy_parcels(result)
        elif result.get("analysis") == "change":
            check_legacy_change(result, source)
        elif result.get("analysis") == "ndvi":
            check_legacy_index(result, source)
    if receipt is None:
        return
    if receipt.layer is not None and receipt.layer != version_stamp(number, dataset, result):
        raise Issue("integrity")
    if receipt.record is not None and receipt.record != result_stamp(number, dataset, result):
        raise Issue("integrity")


def check_download(entries: str, number: int, dataset: str, record: str, source: RevisionSource) -> Json:
    try:
        turns = read_record(entries)
        if not isinstance(turns, list):
            raise Issue("integrity")
        receipts = layer_receipts(turns)
        result = read_record(record)
        if not isinstance(result, dict) or not isinstance(result.get("query"), dict):
            raise Issue("integrity")
        check_layer(receipts, number, dataset, result, source)
        return result
    except (ValueError, TypeError, RecursionError) as exc:
        raise Issue("integrity") from exc
