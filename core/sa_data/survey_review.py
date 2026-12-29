"""Read back check point positions against a fresh hull of original source controls."""

import math
from typing import TYPE_CHECKING

import numpy as np
import shapely as sh  # type: ignore[import-untyped]
from sa_crs import helmert
from sa_crs.hull import classify
from sa_spec.models import HelmertQuery, Issue, Json

if TYPE_CHECKING:
    from sa_data.survey import PointPair


def match(record: Json, key: str, expected: object) -> None:
    actual = record.get(key)
    if key not in record or type(actual) is not type(expected) or actual != expected:
        raise Issue("survey_review")


def observations(pairs: list["PointPair"]) -> tuple[int, helmert.Matrix, helmert.Matrix]:
    """Read the original controls and check points, never the fitted arrays."""
    ordered = sorted(pairs, key=lambda p: p.role != "control")
    count = sum(p.role == "control" for p in ordered)
    source = np.array([(p.east, p.north, p.height) for p in ordered], dtype=np.float64)
    target = np.array([(p.ref_east, p.ref_north, p.ref_height) for p in ordered], dtype=np.float64)
    return count, source, target


def review_spatial(
    pairs: list["PointPair"], query: HelmertQuery, fit: Json, stats: Json, rows: list[Json]
) -> None:
    """Recover the unrounded coefficients before converting angles to degrees and scale to ppm."""
    count, source, target = observations(pairs)
    xyz = helmert.transform(source, query.epsg)
    reference = helmert.reference_coordinates(target, query.target_epsg)
    shift, scale, rotation = helmert.coefficients(xyz, reference, count, query.variant)
    for axis, component in zip("XYZ", shift, strict=True):
        match(fit, "translation" + axis, float(component))
    match(fit, "scalePpm", scale * 1e6)
    rotate = query.variant != "translation_scale"
    if len(fit) != (7 if rotate else 4):
        raise Issue("survey_review")
    if rotate:
        angles = np.rad2deg(rotation / (1 + scale))
        for axis, angle in zip("XYZ", angles, strict=True):
            match(
                fit, "rotation" + axis, float(-angle if query.variant == "coordinate_frame" else angle)
            )
    # Check the three component equations directly, with the same grouping as the fit.
    rx, ry, rz = rotation
    x, y, z = xyz.T
    turns = np.column_stack((ry * z - rz * y, rz * x - rx * z, rx * y - ry * x))
    projected = xyz + (shift + xyz * scale + turns)
    residuals = helmert.transform(projected, query.target_epsg, inverse=True) - target
    lengths = np.linalg.norm(projected - reference, axis=1)
    positions = classify(xyz, count)
    match(stats, "spaceOutside", None if "flat" in positions else positions.count("outside"))
    for i, row in enumerate(rows):
        for j, key in enumerate(("deltaE", "deltaN", "deltaH")):
            match(row, key, float(residuals[i, j]))
        match(row, "spatial", float(lengths[i]))
        match(row, "spacePosition", "control" if i < count else positions[i - count])


def review_plane(pairs: list["PointPair"], fit: Json, rows: list[Json]) -> None:
    count, source, target = observations(pairs)
    start = source[:count].mean(axis=0)
    end = target[:count].mean(axis=0)
    for name, origin in (("sourceOrigin", start), ("targetOrigin", end)):
        match(fit, name, origin[:2].tolist())
        if any(type(component) is not float for component in fit[name]):
            raise Issue("survey_review")
    # Preserve the dot-product order of the recorded fit for an exact readback.
    observed = (source[:, 0] - start[0]) + 1j * (source[:, 1] - start[1])
    reference = (target[:, 0] - end[0]) + 1j * (target[:, 1] - end[1])
    control = observed[:count]
    factor = np.vdot(control, reference[:count]) / np.vdot(control, control)
    match(fit, "a", float(factor.real))
    match(fit, "b", float(factor.imag))
    value = complex(fit["a"], fit["b"])
    shift = complex(*end[:2]) - value * complex(*start[:2])
    match(fit, "translationE", float(shift.real))
    match(fit, "translationN", float(shift.imag))
    match(fit, "scale", float(abs(factor)))
    match(fit, "angle", float(np.angle(factor, deg=True)))
    match(fit, "dh", float(end[2] - start[2]))
    # Absolute distances and RMS alone cannot detect sign changes.
    expected = observed * value - reference
    height = source[:, 2] + fit["dh"] - target[:, 2]
    for i, row in enumerate(rows):
        match(row, "deltaE", float(expected.real[i]))
        match(row, "deltaN", float(expected.imag[i]))
        match(row, "deltaH", float(height[i]))


def review_residuals(stats: Json, rows: list[Json], *, spatial: bool) -> None:
    """Check the displayed residuals against each summary, separately for each role."""
    names = ["deltaE", "deltaN", "deltaH", "horizontal"]
    if spatial:
        names.append("spatial")
    for group in ("control", "check"):
        selected = [r for r in rows if r["role"] == group]
        for row in selected:
            if any(type(row.get(k)) is not float or not math.isfinite(row[k]) for k in names):
                raise Issue("survey_review")
            if spatial and row["spatial"] < 0:
                raise Issue("survey_review")
        data = np.array([[r[name] for r in selected] for name in names], dtype=np.float64)
        lengths = np.hypot(data[0], data[1]) if spatial else np.abs(data[0] + 1j * data[1])
        if group == "check" and not spatial:
            # Check each exported scalar separately from the full vector used by the summary.
            expected = [
                float(abs(np.complex128(complex(e, n)))) for e, n in zip(data[0], data[1], strict=True)
            ]
            if not np.array_equal(expected, data[3]):
                raise Issue("survey_review")
            data[3] = lengths
        elif not np.array_equal(lengths, data[3]):
            raise Issue("survey_review")
        measures = [(2, "Height", "Height"), (3, "Rmse", "Horizontal")]
        if spatial:
            measures.append((4, "Spatial", "Spatial"))
        with np.errstate(over="ignore"):
            for i, field, maximum in measures:
                rms = float(np.sqrt(np.mean(data[i] ** 2)))
                if not math.isfinite(rms):
                    raise Issue("survey_review")
                match(stats, group + field, rms)
                if group == "check":
                    match(stats, "maxCheck" + maximum, float(np.abs(data[i]).max()))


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
