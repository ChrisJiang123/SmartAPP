"""Read one chat in a single SQLite snapshot, including detached versions."""

import re
import sqlite3
from collections.abc import Callable
from contextlib import closing
from typing import Literal

from sa_data.parcels import pacific_pair, review_pacific_edges
from sa_spec.models import PAIR_MAX, PAIR_MIN, Issue, Json, Reply, Strict
from sa_spec.provenance import (
    resolved_params,
    rounded_radius,
    rounded_threshold,
    verify_origins,
    version_turns,
)

from sa_tools.layer_links import check_layer, layer_receipts, lookup_changed, review_exports, verify_blob
from sa_tools.project import ProjectRef, checked_inputs, checked_sources, verify_action, with_readings
from sa_tools.raster_sources import review_headers
from sa_tools.stored_json import read_record


def _blob(db: sqlite3.Connection, table: Literal["vector_exports", "rasters"], key: str) -> None:
    verify_blob(db, table, key)


def _expected_bundle(result: Json) -> tuple[str, Json] | None:
    if result.get("analysis") == "survey" and not result["query"].get("variant"):
        return "surveyBundle", {"checks": result["stats"]["checks"]}
    if result.get("analysis") == "ndvi":
        return "ndviBundle", {"pixels": result["count"]}
    if result.get("analysis") == "buffer":
        return "bufferBundle", {
            "parcels": len(result["rows"]),
            "uncovered": bool(result["query"].get("export_uncovered")),
        }
    return None


def _reference(entry: Json, versions: dict[int, tuple[str, Json]]) -> int:
    keys = {"ndviBundle", "surveyBundle", "bufferBundle"} & entry.keys()
    if not keys:
        return 0
    if len(keys) != 1:
        raise Issue("integrity")
    key = keys.pop()
    record = entry[key]
    if not isinstance(record, dict) or type(record.get("version")) is not int:
        raise Issue("integrity")
    kind, expected = versions[record["version"]]
    if key != kind or set(record) != {"version", "sha256", *expected}:
        raise Issue("integrity")
    if not re.fullmatch("[0-9a-f]{64}", record["sha256"]):
        raise Issue("integrity")
    if any(type(record[k]) is not type(v) or record[k] != v for k, v in expected.items()):
        raise Issue("integrity")
    return 1


def _check(
    db: sqlite3.Connection, chat: str, step: Callable[[int], None], *, with_branches: bool = False
) -> Json:
    nodes: list[Json] = []
    settings: list[Json] = []
    state = db.execute("SELECT head,pending,entries FROM chats WHERE id=?", (chat,)).fetchone()
    if state is None:
        raise Issue("version_missing")
    entries = read_record(state["entries"])
    if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
        raise Issue("integrity")
    inputs: dict[str, list[Json]] = {}
    readings: dict[str, list[Json]] = {}
    source_cache: dict[tuple[str, str, tuple[int, ...], float | None], list[Json]] = {}
    raster_review: list[Json] = []
    radius_review: list[int] = []
    pacific_review: list[int] = []
    pacific_cache: dict[tuple[str, int, int], bool] = {}
    file_count = 0
    rasters: set[str] = set()
    vectors: set[str] = set()
    pending = state["pending"]
    if pending is not None:
        inputs[pending] = checked_sources(db, pending)
        file_count += len(inputs[pending])
    receipts = layer_receipts(entries)
    turns = version_turns(entries)
    parents: dict[int, int] = {}
    expected: dict[int, tuple[str, Json]] = {}
    legacy = 0
    rows = db.execute(
        """SELECT v.num,v.parent,v.dataset,v.result,a.command
        FROM versions v LEFT JOIN actions a ON a.chat=v.chat AND a.num=v.num
        WHERE v.chat=? ORDER BY v.num""",
        (chat,),
    )
    step(1)
    for row in rows:
        step(1)
        n, parent = row["num"], row["parent"]
        if n != len(parents) + 1 or (parent != 0 and parent not in parents):
            raise Issue("integrity")
        parents[n] = parent
        dataset = row["dataset"]
        result = read_record(row["result"])
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("query"), dict)
            or "crs" not in result
        ):
            raise Issue("integrity")
        analysis = result.get("analysis")
        source = result["query"].get("source")
        plane = result["crs"]
        if (
            not with_branches
            and analysis == "buffer"
            and type(source) is int
            and type(plane) is int
            and pacific_pair(source, plane)
        ):
            pair = dataset, source, plane
            if pair not in pacific_cache:
                files, sources = checked_inputs(db, dataset)
                if dataset not in inputs:
                    file_count += len(sources)
                    inputs[dataset] = sources
                pacific_cache[pair] = review_pacific_edges(files, source, plane)
                del files
            if pacific_cache[pair]:
                pacific_review.append(n)
        elif not with_branches and analysis in ("ndvi", "change"):
            # A title change may reuse a large scene. Cache only findings for
            # this transaction, never full files, pixels or external paths.
            keys_for_image = ("red_band", "nir_band") if analysis == "ndvi" else ("band",)
            chosen = tuple(
                number for name in keys_for_image if type(number := result["query"].get(name)) is int
            )
            threshold = None
            if analysis == "change":
                recorded = result["query"].get("threshold")
                if type(recorded) not in (int, float) or not PAIR_MIN <= recorded <= PAIR_MAX:
                    raise Issue("integrity")
                threshold = float(recorded)
            identity = dataset, analysis, chosen, threshold
            if identity not in source_cache:
                files, sources = checked_inputs(db, dataset)
                if dataset not in inputs:
                    file_count += len(sources)
                    inputs[dataset] = sources
                source_cache[identity] = review_headers(
                    analysis, files, selected=chosen, threshold=threshold, step=step
                )
                del files
            raster_review.extend({"version": n, **issue} for issue in source_cache[identity])
        elif dataset not in inputs:
            inputs[dataset] = checked_sources(db, dataset)
            file_count += len(inputs[dataset])
        verify_action(db, chat, row, result)
        check_layer(receipts, n, dataset, result)
        if bundle := _expected_bundle(result):
            expected[n] = bundle
        with_readings(db, dataset, result, inputs[dataset], readings)
        if with_branches:
            title = result["query"].get("title", "")
            if not isinstance(title, str):
                raise Issue("integrity")
            keys = (
                "radius",
                "side",
                "area_unit",
                "export_coverage",
                "export_uncovered",
                "band",
                "threshold",
                "red_band",
                "nir_band",
                "meridian",
                "central",
                "scale_factor",
                "gaussian_height",
                "gaussian_latitude",
                "width",
                "variant",
                "target_epsg",
            )
            params = {k: result["query"][k] for k in keys if result["query"].get(k) is not None}
            settings.append(params | {"crs": result["crs"]})
            nodes.append(
                {
                    "version": n,
                    "parent": parent,
                    "title": title,
                    "command": row["command"],
                    "status": "detached",
                }
            )
        if "origins" in result:
            verify_origins(result["origins"], resolved_params(result), entries, through=turns.get(n, 0))
            # Distinct input spellings may have rounded to the same cache key.
            # Check each verified quote separately from the raster review.
            if (
                not with_branches
                and analysis in ("near", "buffer")
                and rounded_radius(result["origins"])
            ):
                radius_review.append(n)
            if not with_branches and analysis == "change" and rounded_threshold(result["origins"]):
                raster_review.append({"version": n, "source": "pair", "reason": "input_threshold"})
        if "origins" not in result or not row["command"]:
            legacy += 1
        review_exports(db, result, rasters, vectors, _blob)
    step(2)
    if db.execute(
        "SELECT 1 FROM actions WHERE chat=? AND (num IS NULL OR num<1 OR num>?) LIMIT 1",
        (chat, len(parents)),
    ).fetchone():
        raise Issue("integrity")
    head = state["head"]
    if head != 0 and head not in parents:
        raise Issue("integrity")
    if with_branches:
        version = head
        while version:
            nodes[version - 1]["status"] = "current" if version == head else "ancestor"
            version = parents[version]
    if not receipts.keys() <= parents.keys():
        raise Issue("integrity")
    references = 0
    for turn, entry in enumerate(entries, 1):
        if not with_branches and lookup_changed(chat, turn, entry):
            raise Issue("lookup_changed")
        references += _reference(entry, expected)
        if "version" in entry and entry["version"] != 0 and entry["version"] not in parents:
            raise Issue("integrity")
    for row in db.execute("SELECT num FROM redo WHERE chat=? ORDER BY seq DESC", (chat,)):
        if parents.get(row["num"]) != head:
            raise Issue("integrity")
        head = row["num"]
        if with_branches:
            nodes[head - 1]["status"] = "redo"
    if with_branches:
        return {"branches": nodes, "branchParams": settings}
    return {
        **({"rasterReview": raster_review} if raster_review else {}),
        **({"radiusReview": radius_review} if radius_review else {}),
        **({"pacificReview": pacific_review} if pacific_review else {}),
        **({"archiveReferences": references} if references else {}),
        "versions": len(parents),
        "batches": len(inputs),
        "files": file_count,
        "rasters": len(rasters),
        "vectors": len(vectors),
        "legacy": legacy,
        "pending": pending is not None,
    }


def audit(
    _: Strict, project: ProjectRef, step: Callable[[int], None], *, with_branches: bool = False
) -> Reply:
    step(0)
    try:
        with closing(
            sqlite3.connect(project.path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
        ) as db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN")
            return Reply(
                outcome="unchanged", result=_check(db, project.chat, step, with_branches=with_branches)
            )
    except Issue:
        raise
    except (
        sqlite3.Error,
        OSError,
        ValueError,
        LookupError,
        TypeError,
        OverflowError,
        AttributeError,
    ) as exc:
        raise Issue("integrity") from exc
