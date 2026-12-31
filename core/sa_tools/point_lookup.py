"""Read a point from the same saved version as its map, never the source row order."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import TYPE_CHECKING

from sa_spec.models import Issue, Json, PointLookup, Reply

if TYPE_CHECKING:
    from sa_tools.project import ProjectRef


def points(query: PointLookup, project: ProjectRef, step: Callable[[int], None]) -> Reply:
    step(0)
    version, result, _ = project.checked_version(query.version)
    kind = result.get("analysis")
    if kind not in ("projection", "survey"):
        raise Issue("point_result")
    step(1)
    rows = result.get("rows")
    unit = "m" if kind == "survey" else result.get("unit")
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
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise Issue("integrity")
        if row["id"] != query.point_id:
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
    step(2)
    if query.point_id is not None and "point" not in report:
        raise Issue("point_missing")
    return Reply(outcome="unchanged", result=report)
