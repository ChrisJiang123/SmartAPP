"""Reconcile early parcel statistics with the change image without resampling it."""

from sa_data.zonal import FIELDS, _areas, _summary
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


def check_zones(zones: object, stats: Json) -> None:
    if not isinstance(zones, dict):
        raise Issue("integrity")
    rows = zones.get("rows")
    if not isinstance(rows, list) or not rows:
        raise Issue("integrity")
    early = "inside" not in zones
    for row in rows:
        if not isinstance(row, dict):
            raise Issue("integrity")
        _values(row, stats["pixelArea"], early)
        _status(row, early)
