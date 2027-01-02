"""Reconcile early parcel statistics with the change image without resampling it."""

import math

from sa_data.zonal import FIELDS, _areas, _summary
from sa_data.zone_drawing import check_drawing
from sa_spec.models import Issue, Json

from sa_tools.stored_json import stored_number


def _count(row: Json, key: str) -> int:
    value = row.get(key)
    if type(value) is not int or value < 0:
        raise Issue("integrity")
    return value


def _check_values(record: Json, expected: Json) -> None:
    for key, value in expected.items():
        if key not in record or type(record[key]) is not type(value) or record[key] != value:
            raise Issue("integrity")


def _values(record: Json, pixel_area: float, early: bool) -> list[int]:
    values = [_count(record, k) for k in FIELDS]
    shared = _count(record, "shared")
    if shared > sum(values):
        raise Issue("integrity")
    expected = _summary(values, pixel_area, shared)
    if early:
        # The original grid table had no ratios and stored zero in the area
        # column even for polygons with no usable observation.
        for key in ("validPercent", "changedPercent", "nodata"):
            if key in record:
                raise Issue("integrity")
            expected.pop(key)
        expected["area"] = expected["changed"] * pixel_area
    _check_values(record, expected)
    return values


def _status(row: Json, early: bool) -> None:
    grid = stored_number(row, "gridArea")
    whole = stored_number(row, "parcelArea")
    status = row.get("status")
    if not grid:
        if row["pixels"] or status != "outside_grid":
            raise Issue("integrity")
    elif row["valid"]:
        if status != "observed":
            raise Issue("integrity")
    elif row["pixels"]:
        if status != "no_valid":
            raise Issue("integrity")
    elif status not in ("no_center", "shared_only"):
        raise Issue("integrity")
    if early:
        if "extent" in row or "gridPercent" in row:
            raise Issue("integrity")
        # The first release stored the unclamped overlay area.
        _areas(whole, grid, "outside" if not grid else "partial")
        return
    extent = row.get("extent")
    if extent not in ("full", "partial", "outside") or (extent == "outside") != (grid == 0):
        raise Issue("integrity")
    if extent == "full" and grid != whole:
        raise Issue("integrity")
    _check_values(row, _areas(whole, grid, extent))


def check_zones(zones: object, stats: Json, extent: object) -> None:
    if not isinstance(zones, dict):
        raise Issue("integrity")
    rows = zones.get("rows")
    if not isinstance(rows, list) or not rows:
        raise Issue("integrity")
    early = "inside" not in zones
    names: set[str] = set()
    mapped: set[str] = set()
    counts = [0] * len(FIELDS)
    for row in rows:
        if not isinstance(row, dict):
            raise Issue("integrity")
        name = row.get("id")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise Issue("integrity")
        names.add(name)
        for index, value in enumerate(_values(row, stats["pixelArea"], early)):
            counts[index] += value
        _status(row, early)
        if row["gridArea"] > 0:
            mapped.add(name)
    outside = zones.get("outside")
    if not isinstance(outside, dict) or _count(outside, "shared"):
        raise Issue("integrity")
    other = _values(outside, stats["pixelArea"], early)
    if any(a + b != stats[key] for key, a, b in zip(FIELDS, counts, other, strict=True)):
        raise Issue("integrity")

    shared = sum(row["shared"] for row in rows)
    inside = _summary(counts, stats["pixelArea"], shared)
    _check_values(
        zones,
        {
            "unobserved": sum(not row["valid"] for row in rows),
            "changed": inside["changed"],
            "shared": shared,
        },
    )
    if early:
        if "partial" in zones:
            raise Issue("integrity")
        if "parcels" not in zones:
            # The first partition table had no clipped drawing layer.
            return
    else:
        if not isinstance(zones["inside"], dict):
            raise Issue("integrity")
        extents = {row["extent"] for row in rows}
        inside.update(
            _areas(
                math.fsum(row["parcelArea"] for row in rows),
                math.fsum(row["gridArea"] for row in rows),
                next(iter(extents)) if len(extents) == 1 else "partial",
            )
        )
        _check_values(zones["inside"], inside)
        if _count(zones, "partial") != sum(row["extent"] == "partial" for row in rows):
            raise Issue("integrity")
    parcels = zones.get("parcels")
    if not isinstance(parcels, list) or len(parcels) != len(mapped):
        raise Issue("integrity")
    for shape in parcels:
        if (
            not isinstance(shape, dict)
            or not isinstance(shape.get("id"), str)
            or shape["id"] not in mapped
        ):
            raise Issue("integrity")
        mapped.remove(shape["id"])
    check_drawing(parcels, extent)
