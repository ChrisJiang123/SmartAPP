"""Read a parcel already on the map. A buffer may include a zero-coverage row."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import TYPE_CHECKING

from sa_spec import area as areas
from sa_spec import zh
from sa_spec.models import DetailedIssue, Issue, Json, ParcelLookup, Reply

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


# Count and population in which a zero can be observed. A pixel assigned
# to the parcel may be missing in either image or both, but only a valid
# pair can be classified as increased, decreased or stable.
_ZONE_COUNTS = {
    "valid_count": ("valid", "pixels"),
    "invalid_count": ("nodata", "pixels"),
    "before_only_invalid_count": ("beforeInvalid", "pixels"),
    "after_only_invalid_count": ("afterInvalid", "pixels"),
    "both_invalid_count": ("bothInvalid", "pixels"),
    "change_count": ("changed", "valid"),
    "increase_count": ("increase", "valid"),
    "decrease_count": ("decrease", "valid"),
    "stable_count": ("stable", "valid"),
}


def _zone(key: str, version: int, data: Json, metric: str | None = None) -> Json:
    zones = data["zonal"]
    row = _match(zones.get("rows"), key)
    # A parcel outside the scene has a row and no polygon in the clipped layer.
    # Earlier projects may also have a table without the drawing layer.
    outline = _match(zones.get("parcels", []), key)
    if row is None:
        raise Issue("parcel_missing" if outline is None else "integrity")
    status = row.get("status")
    if status not in ("observed", "no_valid", "shared_only", "no_center", "outside_grid"):
        raise Issue("integrity")
    if type(data.get("crs")) is not int or (outline is not None and status == "outside_grid"):
        raise Issue("integrity")
    for field in ("pixels", "valid", "changed"):
        if type(row.get(field)) is not int or row[field] < 0:
            raise Issue("integrity")
    if not row["changed"] <= row["valid"] <= row["pixels"]:
        raise Issue("integrity")
    if (status == "observed") != (row["valid"] > 0) or (status in ("observed", "no_valid")) != (
        row["pixels"] > 0
    ):
        raise Issue("integrity")
    area = row.get("area")
    if row["valid"]:
        if (
            isinstance(area, bool)
            or not isinstance(area, (int, float))
            or not math.isfinite(area)
            or area < 0
        ):
            raise Issue("integrity")
    elif area is not None:
        # The original table used 0.0 even for unobserved rows. Normalize
        # the answer only, leaving the version and its archive untouched.
        if "inside" in zones or "extent" in row or type(area) not in (float, int) or area != 0:
            raise Issue("integrity")
        row = {**row, "area": None}
    zone = {
        field: row.get(field) for field in ("status", "extent", "pixels", "valid", "changed", "area")
    }
    result: Json = {
        "id": key,
        "version": version,
        "analysis": "change",
        "crs": data["crs"],
        "mapped": outline is not None,
        "zone": zone,
    }
    if metric == "assigned_count":
        # The assigned population itself may be zero. Outside the image
        # there is no observation to report, even when the stored sum is 0.
        result["zoneCount"] = {
            "field": metric,
            "count": None if status == "outside_grid" else row["pixels"],
        }
    elif metric is not None and metric in _ZONE_COUNTS:
        field, population = _ZONE_COUNTS[metric]
        total = row[population]
        # The first layout did not store the invalid total. Subtract once
        # so a centre missing in both images still counts just once.
        count = row["pixels"] - row["valid"] if field == "nodata" else row.get(field)
        if type(count) is not int or not 0 <= count <= total:
            raise Issue("integrity")
        result["zoneCount"] = {"field": metric, "count": count if total else None}
    return result


def parcels(query: ParcelLookup, project: ProjectRef, step: Callable[[int], None]) -> Reply:
    step(0)
    version, data, files = project.checked_version(query.version)
    kind = data.get("analysis")
    if kind == "change" and isinstance(data.get("zonal"), dict):
        if query.measurement:
            raise Issue("parcel_measure")
        step(1)
        zone_report = _zone(query.parcel_id, version, data, query.zone_metric)
        if query.zone_metric in ("change_percent", "valid_percent"):
            from sa_data.zonal import pixel_percent

            zone = zone_report["zone"]
            if query.zone_metric == "change_percent":
                part, total = zone["changed"], zone["valid"]
            else:
                part, total = zone["valid"], zone["pixels"]
            zone_report["zoneMetric"] = {
                "field": query.zone_metric,
                "numerator": part,
                "denominator": total,
                "percent": pixel_percent(part, total),
            }
        notes = []
        if query.identifier_source:
            from sa_data.parcels import checked_zone_identifier

            origin = checked_zone_identifier(files, data, query.parcel_id)
            zone_report["identifierSource"] = origin
            if origin["trimmed"]:
                notes.append(zh.PARCEL_ID_TRIMMED)
            if not zone_report["mapped"]:
                outside = zone_report["zone"]["status"] == "outside_grid"
                notes.append(zh.ZONE_ID_OUTSIDE if outside else zh.ZONE_TABLE_ONLY)
        step(2)
        return Reply(outcome="unchanged", result=zone_report, notices=notes)
    if query.change_only or query.zone_metric:
        raise Issue("parcel_change")
    if kind not in ("near", "buffer"):
        raise Issue("parcel_result")
    step(1)
    from sa_data.parcels import review_pacific_edges, saved_pacific_pair

    grids = saved_pacific_pair(data)
    if grids and review_pacific_edges(files, *grids):
        raise DetailedIssue("crs", zh.PACIFIC_QUERY.format(version=version))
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
    if query.identifier_source:
        from sa_data.parcels import checked_identifier

        report["identifierSource"] = checked_identifier(files, data, key)
    if query.measurement:
        if kind == "near" and query.measurement in ("covered", "remaining", "coverage_percent"):
            raise Issue("parcel_coverage")
        if query.measurement == "distance":
            from sa_data.parcels import checked_reference

            source, names = checked_reference(files, data)
            report["referenceFile"] = source
        if query.site_label:
            # A renamed map title cannot establish the target of a distance.
            target = data["query"].get("site_label")
            if kind == "near" and target is None and names == {zh.WATER_SITE}:
                # Old near searches had no typed target. A name in the
                # parcel file or a changed title cannot identify the sites.
                target = zh.WATER_SITE
            if names.difference({query.site_label}):
                raise Issue("parcel_site")
            if data.get("referenceReview") or query.site_label != target:
                raise Issue("parcel_site")
            report["site_label"] = target
        report["measurement"] = query.measurement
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
        if query.measurement == "coverage_percent":
            from sa_data.buffer_geometry import check_remainder

            check_remainder(values["area"], values["covered"], values["remaining"])
            percent = areas.coverage_percent(values["area"], values["covered"])
            # Never turn a stored sliver into a claim of complete or zero coverage.
            if (percent == 100 and values["remaining"]) or (percent == 0 and values["covered"]):
                raise Issue("balance")
            report["coveragePercent"] = percent
        if query.measurement == "distance":
            from sa_data.distance_line import nearest_segment

            report["segment"], report["referenceFeature"] = nearest_segment(
                shape.get("geometry"), data.get("water"), values["distance"]
            )
    step(2)
    ties = report.get("segment", {}).get("ties", 0)
    notices = [zh.PARCEL_TIE.format(count=ties)] if ties > 1 else []
    if query.identifier_source:
        origin = report["identifierSource"]
        if origin["generated"]:
            notices.append(zh.PARCEL_ID_TEMPORARY)
        if origin["trimmed"]:
            notices.append(zh.PARCEL_ID_TRIMMED)
    if row is not None and query.area_unit is not None:
        metric = query.measurement
        if metric not in ("area", "covered", "remaining"):
            raise Issue("params")
        # Keep the original square metres and convert just this field once.
        # A missing row must never acquire a synthetic display value.
        original = report["row"][metric]
        factor = areas.factor(query.area_unit)
        shown = original * factor
        if not math.isfinite(shown) or (original and not shown):
            raise Issue("integrity")
        report.update(displayArea=shown, displayFactor=factor, displayUnit=query.area_unit)
        if query.area_unit != "平方米":
            value = areas.convert(original, query.area_unit)
            if not math.isfinite(value) or (original and not value):
                raise Issue("integrity")
            report["displayValue"] = value
            notices.append(zh.PARCEL_UNIT_NOTE.format(unit=query.area_unit))
    return Reply(outcome="unchanged", result=report, notices=notices)
