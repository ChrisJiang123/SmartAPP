"""Review unstamped parcel tables before sharing them with a map or download."""

import math

from sa_spec import area as areas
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


def _identifier(row: Json) -> str:
    key = row.get("id")
    if not isinstance(key, str) or not key.strip() or not key.isprintable():
        raise Issue("integrity")
    return key


def _marks(result: Json, split: bool) -> dict[str, bool]:
    parcels = result.get("parcels")
    if not isinstance(parcels, list) or not parcels:
        raise Issue("integrity")
    marked: dict[str, bool] = {}
    for item in parcels:
        if not isinstance(item, dict):
            raise Issue("integrity")
        key = _identifier(item)
        hit = item.get("hit")
        if type(hit) is not bool or key in marked:
            raise Issue("integrity")
        if split and hit:
            shape = item.get("coverage")
            if not isinstance(shape, dict) or not shape.get("coordinates"):
                raise Issue("integrity")
        elif "coverage" in item:
            raise Issue("integrity")
        marked[key] = hit
    count = result.get("count")
    if type(count) is not int or count != sum(marked.values()):
        raise Issue("integrity")
    return marked


def _display(result: Json, query: Json, split: bool) -> None:
    # Near counts entire selected parcels. Only the buffer reports the intersection.
    value = stored_number(result, "covered" if split else "area")
    if stored_number(result, "mu") != areas.convert(value, "亩"):
        raise Issue("integrity")
    if "area_unit" not in query:
        if result.keys() & {"displayUnit", "displayArea", "displayFactor"}:
            raise Issue("integrity")
        return
    unit = query["area_unit"]
    if not split or not isinstance(unit, str) or result.get("displayUnit") != unit:
        raise Issue("integrity")
    try:
        factor = areas.factor(query["area_unit"])
    except KeyError:
        raise Issue("integrity") from None
    if stored_number(result, "displayArea") != value * factor:
        raise Issue("integrity")
    # The first layout predated both the desktop multiplier and the balance lines.
    has_factor = "displayFactor" in result or "areaSummary" in result
    if has_factor and stored_number(result, "displayFactor") != factor:
        raise Issue("integrity")


def _exports(result: Json, split: bool, uncovered: int) -> None:
    query = result["query"]
    cover = query.get("export_coverage", False)
    rest = query.get("export_uncovered", False)
    if type(cover) is not bool or type(rest) is not bool or (cover and rest):
        raise Issue("integrity")
    if cover or rest:
        if not split or not isinstance(result.get("gpkgId"), str) or not result["gpkgId"]:
            raise Issue("integrity")
    elif "gpkgId" in result:
        raise Issue("integrity")
    for enabled, field, count in (
        (cover, "coverageCount", result["count"]),
        (rest, "uncoveredCount", uncovered),
    ):
        if enabled:
            if type(result.get(field)) is not int or result[field] != count:
                raise Issue("integrity")
        elif field in result:
            raise Issue("integrity")


def check_legacy_parcels(result: Json) -> None:
    rows, query = result.get("rows"), result.get("query")
    if not isinstance(rows, list) or not isinstance(query, dict):
        raise Issue("integrity")
    side = query.get("side")
    radius = stored_number(query, "radius")
    if query.get("unit") != "m" or radius <= 0 or side not in ("all", "east", "west"):
        raise Issue("integrity")
    split = result["analysis"] == "buffer"
    _display(result, query, split)
    marks = _marks(result, split)
    for row in rows:
        if not isinstance(row, dict):
            raise Issue("integrity")
        hit = marks.pop(_identifier(row), None)
        distance, area = stored_number(row, "distance"), stored_number(row, "area")
        if hit is None or distance < 0 or area <= 0:
            raise Issue("integrity")
        if not split:
            if not hit or distance > radius or row.keys() & {"covered", "remaining"}:
                raise Issue("integrity")
            continue
        covered = stored_number(row, "covered")
        if hit != (covered > 0):
            raise Issue("integrity")
        # The original exporter used subtraction. Later exports stored the
        # polygon difference, which is checked against the same map below.
        if stored_number(row, "remaining") < 0:
            raise Issue("integrity")

    # A side filter leaves excluded polygons on the map. Without a side
    # filter a buffer must list even the parcels with zero coverage.
    if any(marks.values()) or (marks and split and side == "all"):
        raise Issue("integrity")
    if stored_number(result, "area") != _sum(rows, "area"):
        raise Issue("integrity")
    from sa_data.distance_line import check_map_rows

    uncovered = check_map_rows(result, split=split, side=query["side"], radius=radius)
    _exports(result, split, uncovered)
    if not split:
        return
    for field in ("covered", "remaining"):
        if stored_number(result, field) != _sum(rows, field):
            raise Issue("integrity")
    zone = stored_number(result, "zoneArea")
    if stored_number(result, "outside") != _left(zone, result["covered"]):
        raise Issue("integrity")
