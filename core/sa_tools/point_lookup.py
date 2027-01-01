"""Read a point from the same saved version as its map, never the source row order."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import TYPE_CHECKING

from sa_spec.models import Issue, Json, PointLookup, Reply

if TYPE_CHECKING:
    from sa_tools.project import ProjectRef


def _residual(row: Json, field: str) -> int | float:
    value = row.get(field)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise Issue("integrity")
    if field in ("horizontal", "spatial") and value < 0:
        raise Issue("integrity")
    return value


def _peak(rows: list[Json], metric: str) -> Json:
    # Use the actual per-point report. The vector reduction in some older
    # summaries and the scalar row lengths can differ in the last digit.
    field = {"horizontal": "horizontal", "height": "deltaH", "spatial": "spatial"}[metric]
    best: Json = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("role") not in ("control", "check"):
            raise Issue("integrity")
        if row["role"] != "check":
            continue
        value = _residual(row, field)
        magnitude = abs(value) if metric == "height" else value
        if not isinstance(row.get("id"), str):
            raise Issue("integrity")
        if not best or magnitude > best["magnitude"]:
            best = {
                "metric": metric,
                "magnitude": magnitude,
                "value": value,
                "ids": [row["id"]],
                "count": 1,
            }
        elif magnitude == best["magnitude"]:
            best.pop("value", None)
            best["count"] += 1
            if len(best["ids"]) < 3:
                best["ids"].append(row["id"])
    if not best:
        raise Issue("integrity")
    return best


def points(query: PointLookup, project: ProjectRef, step: Callable[[int], None]) -> Reply:
    step(0)
    version, result, _ = project.checked_version(query.version)
    kind = result.get("analysis")
    if (query.peak or query.residual) and kind != "survey":
        raise Issue("point_survey")
    if kind not in ("projection", "survey"):
        raise Issue("point_result")
    step(1)
    rows = result.get("rows")
    # The first three-degree strip records have no unit. check_projection
    # permits that omission only on verified, metre-based strip results.
    unit = "m" if kind == "survey" else result.get("unit", "m")
    crs = result.get("crs")
    if (
        not isinstance(rows, list)
        or not rows
        or unit not in ("m", "degree")
        or (crs is not None and type(crs) is not int)
    ):
        raise Issue("integrity")
    report: Json = {
        "version": version,
        "analysis": kind,
        "count": len(rows),
        "unit": unit,
        "crs": crs,
    }
    selected = query.point_id
    if "spatial" in (query.peak, query.residual):
        # The model and every row have already been checked together.
        # Spatial residuals predate the optional peak summary.
        model = result.get("query")
        if not isinstance(model, dict):
            raise Issue("integrity")
        if model.get("variant") is None:
            raise Issue("point_spatial")
    if query.peak:
        peak = _peak(rows, query.peak)
        report["peak"] = peak
        if peak["count"] == 1:
            selected = peak["ids"][0]
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise Issue("integrity")
        if row["id"] != selected:
            continue
        if "point" in report:
            raise Issue("point_duplicate")
        for field in ("east", "north"):
            value = row.get(field)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise Issue("integrity")
        report["point"] = {field: row[field] for field in ("id", "east", "north")}
        if query.residual:
            if row.get("role") not in ("check", "control"):
                raise Issue("integrity")
            report["residual"] = {
                "role": row["role"],
                "field": query.residual,
                "value": _residual(row, query.residual),
            }
    step(2)
    if selected is not None and "point" not in report:
        raise Issue("point_missing")
    if query.axis:
        # Geographic point rows share storage keys with projected rows, but
        # only the unit of this saved version determines which names apply.
        angular = query.axis in ("longitude", "latitude")
        if angular != (unit == "degree"):
            raise Issue("point_metre" if angular else "point_degree")
        field = "east" if query.axis in ("east", "longitude") else "north"
        report["coordinate"] = {"axis": query.axis, "value": report["point"][field]}
    return Reply(outcome="unchanged", result=report)
