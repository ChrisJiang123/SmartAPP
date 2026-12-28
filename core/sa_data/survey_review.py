"""Read back check point positions against a fresh hull of original source controls."""

import math
from typing import TYPE_CHECKING

import shapely as sh  # type: ignore[import-untyped]
from sa_spec.models import Issue, Json

if TYPE_CHECKING:
    from sa_data.survey import PointPair


def match(record: Json, key: str, expected: object) -> None:
    actual = record.get(key)
    if type(actual) is not type(expected) or actual != expected:
        raise Issue("survey_review")


def review_positions(
    pairs: list["PointPair"], stats: Json, rows: list[Json], boundary: list[list[float]]
) -> Json:
    controls = [p for p in pairs if p.role == "control"]
    checks = [p for p in pairs if p.role == "check"]
    if len(pairs) != len(rows) or not all(isinstance(row, dict) for row in rows):
        raise Issue("survey_review")
    match(stats, "controls", len(controls))
    match(stats, "checks", len(checks))
    hull = sh.MultiPoint([(p.east, p.north) for p in controls]).convex_hull
    if (
        not isinstance(hull, sh.Polygon)
        or not hull.is_valid
        or not math.isfinite(hull.area)
        or hull.area <= 0
        or boundary != [list(x) for x in hull.exterior.coords]
    ):
        raise Issue("survey_review")

    east = [p.east for p in checks]
    north = [p.north for p in checks]
    interior = sh.contains_xy(hull, east, north)
    intersects = sh.intersects_xy(hull, east, north)
    distances = sh.distance(hull, sh.points(east, north)).tolist()
    positions = [
        "inside" if a else "boundary" if b else "outside"
        for a, b in zip(interior, intersects, strict=True)
    ]
    for i, (pair, row) in enumerate(zip(controls + checks, rows, strict=True)):
        j = i - len(controls)
        match(row, "id", pair.name)
        match(row, "role", pair.role)
        match(row, "east", pair.east)
        match(row, "north", pair.north)
        match(row, "position", "control" if j < 0 else positions[j])
        match(row, "outsideM", 0.0 if j < 0 else distances[j])
    match(stats, "outside", positions.count("outside"))
    match(stats, "maxOutside", max(distances))
    return {
        "hullArea": float(hull.area),
        "inside": positions.count("inside"),
        "boundary": positions.count("boundary"),
    }
