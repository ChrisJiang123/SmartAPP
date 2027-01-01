"""Review unstamped parcel tables before sharing them with a map or download."""

import math

from sa_spec.models import Issue, Json

from sa_tools.stored_json import stored_number


def _left(area: float, covered: float) -> float:
    from sa_data.buffer_geometry import remainder

    try:
        return remainder(area, covered)
    except Issue as exc:
        raise Issue("integrity") from exc


def _sum(rows: list[Json], key: str) -> float:
    try:
        return math.fsum(row[key] for row in rows)
    except OverflowError as exc:
        raise Issue("integrity") from exc


def check_legacy_parcels(result: Json) -> None:
    rows = result.get("rows")
    if not isinstance(rows, list):
        raise Issue("integrity")
    for row in rows:
        if not isinstance(row, dict) or stored_number(row, "distance") < 0:
            raise Issue("integrity")
        area = stored_number(row, "area")
        if area <= 0:
            raise Issue("integrity")
        covered = stored_number(row, "covered")
        # These are the original binary64 operands, not rounded report columns.
        # Both generations recorded max(0, area - covered) for each parcel.
        if stored_number(row, "remaining") != _left(area, covered):
            raise Issue("integrity")

    for field in ("area", "covered", "remaining"):
        if stored_number(result, field) != _sum(rows, field):
            raise Issue("integrity")
    zone = stored_number(result, "zoneArea")
    if stored_number(result, "outside") != _left(zone, result["covered"]):
        raise Issue("integrity")
