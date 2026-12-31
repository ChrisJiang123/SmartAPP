"""Read a parcel already on the map. A buffer may include a zero-coverage row."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import TYPE_CHECKING

from sa_spec.models import Issue, Json, ParcelLookup, Reply

if TYPE_CHECKING:
    from sa_tools.project import ProjectRef


def _match(records: object, key: str) -> Json | None:
    if not isinstance(records, list):
        raise Issue("integrity")
    found: Json | None = None
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("id"), str):
            raise Issue("integrity")
        if record["id"] == key:
            if found is not None:
                raise Issue("integrity")
            found = record
    return found


def parcels(query: ParcelLookup, project: ProjectRef, step: Callable[[int], None]) -> Reply:
    step(0)
    version, data, _ = project.checked_version(query.version)
    kind = data.get("analysis")
    if kind not in ("near", "buffer"):
        raise Issue("parcel_result")
    step(1)
    key = query.parcel_id
    shape = _match(data.get("parcels"), key)
    row = _match(data.get("rows"), key)
    if shape is None:
        raise Issue("parcel_missing" if row is None else "integrity")
    hit = shape.get("hit")
    if type(hit) is not bool or type(data.get("crs")) is not int:
        raise Issue("integrity")
    if (hit and row is None) or (kind == "near" and not hit and row is not None):
        raise Issue("integrity")
    report: Json = {"id": key, "version": version, "crs": data["crs"], "analysis": kind, "hit": hit}
    if row is not None:
        fields = ["area", "distance"]
        if kind == "buffer":
            fields.extend(["covered", "remaining"])
        values: Json = {"id": key}
        for field in fields:
            value = row.get(field)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
            ):
                raise Issue("integrity")
            values[field] = value
        report["row"] = values
    step(2)
    return Reply(outcome="unchanged", result=report)
