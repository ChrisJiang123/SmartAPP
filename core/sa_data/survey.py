"""Planar and geocentric least-squares fits on common points, with independent check residuals."""

import csv
import hashlib
import io
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import numpy as np
import shapely as sh  # type: ignore[import-untyped]
from numpy.typing import NDArray
from pyproj.exceptions import ProjError
from sa_crs import helmert
from sa_crs.hull import classify
from sa_crs.plane import check_locations, expected_prefix, invalid_locations
from sa_spec import zh
from sa_spec.models import (
    CoordinateIssue,
    DetailedIssue,
    File,
    HelmertQuery,
    Issue,
    Json,
    Reply,
    SurveyQuery,
)

from sa_data import memory
from sa_data.csv_points import (
    MAX_LINE,
    MAX_NAME,
    CsvChoice,
    RowErrors,
    alternate_reading,
    coordinate,
    decode_table,
    pair_reading,
    read_line,
    row_detail,
)
from sa_data.survey_review import review_plane, review_positions, review_residuals, review_spatial

FIELDS = ("id", "role", "e", "n", "h", "ref_e", "ref_n", "ref_h")
LEGACY = ("id", "role", "x", "y", "z", "ref_x", "ref_y", "ref_z")
type Matrix = NDArray[np.float64]


@dataclass(frozen=True)
class PointPair:
    name: str
    role: str
    east: float
    north: float
    height: float
    ref_east: float
    ref_north: float
    ref_height: float
    line: int
    source_columns: str
    reference_columns: str


# Normalised digest of archive B's nine generated survey_points.sample() records.
# Neither filename, physical column order nor the placement of quotes identifies the example.
EXAMPLE_DIGEST = "a9506067073a021f00e2d550c59bf405a570f107ce1c1e8956a3018adf9a3cd5"


def survey_example(rows: list[PointPair]) -> bool:
    if len(rows) != 9:
        return False
    values = sorted(
        (r.name, r.role, r.east, r.north, r.height, r.ref_east, r.ref_north, r.ref_height) for r in rows
    )
    raw = json.dumps(values, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest() == EXAMPLE_DIGEST


def survey_record(first: str, lines: Iterator[tuple[int, str]]) -> list[str]:
    # csv.reader may request several physical lines for one quoted record. Bound the
    # entire record, retain its starting line and keep embedded line breaks invalid.
    def limited() -> Iterator[str]:
        remaining = MAX_LINE - len(first)
        if remaining < 0:
            raise Issue("length")
        yield first
        for _, part in lines:
            remaining -= len(part)
            if remaining < 0:
                raise Issue("length")
            yield part

    try:
        fields = next(csv.reader(limited(), strict=True))
    except (csv.Error, StopIteration) as exc:
        raise Issue("quote") from exc
    return fields


class SavedPairTable(File):
    """Internal input for rechecking original bytes with the previous role parsing rule."""


def cell_text(text: str) -> str:
    return text if "\n" in text or "\r" in text else text.strip()


# Archive B, survey_points._coordinate. This is a CSV input limit, not a survey tolerance.
PAIR_COORDINATE_LIMIT = 100_000_000


def pair_coordinate(text: str, field: str) -> float:
    value = coordinate(text, field)
    if abs(value) >= PAIR_COORDINATE_LIMIT:
        raise DetailedIssue(
            "survey_rows", zh.PAIR_RANGE.format(field=field, limit=PAIR_COORDINATE_LIMIT)
        )
    return value


def read_pairs(file: File, decoded: tuple[str, str] | None = None) -> tuple[list[PointPair], str]:
    rows, encoding, _ = pair_table(file, decoded)
    return rows, encoding


def pair_table(file: File, decoded: tuple[str, str] | None = None) -> tuple[list[PointPair], str, Json]:
    encoding, text = decoded or decode_table(file)
    # Physical records use CR, LF or CRLF. Include the header in the memory estimate.
    records = 1 + text.count("\n") + text.count("\r") - text.count("\r\n")
    try:
        if 4 * len(text) + 4096 * records > memory.available():
            raise Issue("survey_memory")
    except OSError as exc:
        raise Issue("survey_memory") from exc
    reader = io.StringIO(text, newline="")
    try:
        header = read_line(reader.readline())
        names = [v.casefold() for v in header]
    except Issue as exc:
        raise Issue("survey_header") from exc
    columns = FIELDS
    if len(names) != len(FIELDS):
        raise Issue("survey_header")
    if set(names) == set(LEGACY):
        if not file.xy_order:
            raise CsvChoice("xy_order", file.name, zh.CSV_AXIS_OPTIONS)
        columns = (
            LEGACY if file.xy_order == "EN" else ("id", "role", "y", "x", "z", "ref_y", "ref_x", "ref_z")
        )
    elif set(names) != set(FIELDS):
        raise Issue("survey_header")
    order = [names.index(col) for col in columns]
    rows = []

    def label(indices: list[int]) -> str:
        fields = zh.PAIR_FIELDS.join(header[j] for j in indices)
        positions = zh.PAIR_FIELDS.join(str(j + 1) for j in indices)
        return zh.CSV_FIELD_POSITION.format(field=fields, columns=positions)

    labels = [label([j]) for j in order]
    source_label = label(order[2:4])
    target_label = label(order[5:7])
    ids: dict[str, int] = {}
    source: dict[tuple[float, float], int] = {}
    target: dict[tuple[float, float], int] = {}
    errors: list[str] = []
    failures = 0
    lines = enumerate(reader, 2)
    for i, line in lines:
        try:
            fields = survey_record(line, lines)
            if len(fields) != len(columns):
                raise DetailedIssue(
                    "survey_rows", zh.CSV_WIDTH.format(actual=len(fields), expected=len(columns))
                )
            # Archive B checks the exact role before validating the ID. Report only
            # this error when the same record contains multiple invalid fields.
            role = fields[order[1]]
            if isinstance(file, SavedPairTable):
                role = cell_text(role)
            if role not in ("control", "check"):
                raise DetailedIssue("survey_rows", zh.PAIR_ROLE.format(field=labels[1]))
            name = cell_text(fields[order[0]])
            if not name or len(name) > MAX_NAME or not name.isprintable():
                raise DetailedIssue("survey_rows", zh.CSV_ID.format(field=labels[0], limit=MAX_NAME))
            raw = (cell_text(fields[j]) for j in order[2:])
            e, n, h, re, rn, rh = (
                pair_coordinate(value, field) for field, value in zip(labels[2:], raw, strict=True)
            )
            for first, fields_used in (
                (ids.get(name), labels[0]),
                (source.get((e, n)), source_label),
                (target.get((re, rn)), target_label),
            ):
                if first is not None:
                    raise DetailedIssue(
                        "survey_rows",
                        zh.CSV_DUPLICATE.format(first=first, fields=fields_used),
                    )
            ids[name] = i
            source[e, n] = i
            target[re, rn] = i
            rows.append(PointPair(name, role, e, n, h, re, rn, rh, i, source_label, target_label))
        except Issue as exc:
            failures += 1
            if len(errors) < 8:
                errors.append(row_detail(i, exc))
    if failures:
        raise RowErrors(failures, errors)
    # Keep original spelling after resolving roles, independent of physical CSV column order.
    axes = ("east", "north", "height")
    mapping = {
        role: {axis: header[order[start + i]] for i, axis in enumerate(axes)}
        for role, start in (("source", 2), ("reference", 5))
    }
    return rows, encoding, mapping


def positions(source: Matrix, controls: int) -> tuple[list[str], list[float], list[list[float]]]:
    hull = sh.convex_hull(sh.multipoints(source[:controls, :2]))
    if not hull.is_valid or hull.area <= 0:
        raise Issue("survey_degenerate")
    points = sh.points(source[controls:, :2])
    covered = sh.covers(hull, points)
    inside = sh.contains(hull, points)
    labels = np.where(inside, "inside", np.where(covered, "boundary", "outside"))
    distances = sh.distance(hull, points)
    return labels.tolist(), distances.tolist(), sh.get_coordinates(hull).tolist()


def prepare(rows: list[PointPair]) -> tuple[list[PointPair], int, Matrix, Matrix]:
    count = sum(r.role == "control" for r in rows)
    if min(count, len(rows) - count) < 3:
        raise Issue("survey_count")
    rows = sorted(rows, key=lambda row: row.role != "control")
    src = np.array([(r.east, r.north, r.height) for r in rows], dtype=np.float64)
    dst = np.array([(r.ref_east, r.ref_north, r.ref_height) for r in rows], dtype=np.float64)
    # Thresholds and minimum group sizes are preserved from the archived survey reader and fitter.
    for points in (src, dst):
        for group in (points[:count, :2], points[count:, :2]):
            s = np.linalg.svd(group - group.mean(axis=0), compute_uv=False)
            if s[0] < 1e-6 or s[1] / s[0] < 1e-6:
                raise Issue("survey_degenerate")
    return rows, count, src, dst


def solve(
    rows: list[PointPair], spatial: HelmertQuery | None = None
) -> tuple[Json, Json, list[Json], list[list[float]]]:
    rows, count, src, dst = prepare(rows)
    locations: list[str] = []
    if spatial:
        source = helmert.transform(src, spatial.epsg)
        reference = helmert.reference_coordinates(dst, spatial.target_epsg)
        fit, predicted = helmert.fit_geocentric(source, reference, count, spatial.variant)
        adjusted = helmert.transform(predicted, spatial.target_epsg, inverse=True)
        check_locations(spatial.target_epsg, adjusted[:, 0].tolist(), adjusted[:, 1].tolist())
        delta = adjusted - dst
        error_3d = np.linalg.norm(predicted - reference, axis=1)
        locations = classify(source, count)
    else:
        fit, delta = plane_fit(src, dst, count)
        error_3d = None
    dz = delta[:, 2]
    # The archived plane fit uses NumPy's complex magnitude for peaks and RMSE.
    horizontal = (
        np.hypot(delta[:, 0], delta[:, 1]) if spatial else np.abs(delta[:, 0] + 1j * delta[:, 1])
    )
    # Archive B exports abs of each complex scalar but reduces the vector magnitudes above.
    row_lengths = horizontal
    if not spatial:
        residual = delta[count:, 0] + 1j * delta[count:, 1]
        row_lengths = horizontal.copy()
        row_lengths[count:] = [float(abs(r)) for r in residual]
    labels, distances, hull = positions(src, count)
    result: list[Json] = []
    for i, row in enumerate(rows):
        result.append(
            {
                "id": row.name,
                "role": row.role,
                "east": row.east,
                "north": row.north,
                "deltaE": float(delta[i, 0]),
                "deltaN": float(delta[i, 1]),
                "deltaH": float(dz[i]),
                "horizontal": float(row_lengths[i]),
                "position": "control" if i < count else labels[i - count],
                "outsideM": 0.0 if i < count else distances[i - count],
            }
        )
        if error_3d is not None:
            result[-1]["spatial"] = float(error_3d[i])
            result[-1]["spacePosition"] = "control" if i < count else locations[i - count]

    def rms(values: Matrix) -> float:
        return float(np.sqrt(np.mean(values**2)))

    stats: Json = {
        "controls": count,
        "checks": len(rows) - count,
        "controlRmse": rms(horizontal[:count]),
        "checkRmse": rms(horizontal[count:]),
        "controlHeight": rms(dz[:count]),
        "checkHeight": rms(dz[count:]),
        "maxCheckHorizontal": float(horizontal[count:].max()),
        "maxCheckHeight": float(np.abs(dz[count:]).max()),
        "outside": labels.count("outside"),
        "maxOutside": max(distances),
    }
    if error_3d is not None:
        stats.update(
            controlSpatial=rms(error_3d[:count]),
            checkSpatial=rms(error_3d[count:]),
            maxCheckSpatial=float(error_3d[count:].max()),
            spaceOutside=None if "flat" in locations else locations.count("outside"),
        )
    return fit, stats, result, hull


def plane_fit(src: Matrix, dst: Matrix, count: int) -> tuple[Json, Matrix]:
    start = src[:count].mean(axis=0)
    end = dst[:count].mean(axis=0)
    centered = src - start
    reference = dst - end
    xy = centered[:, 0] + 1j * centered[:, 1]
    ref = reference[:, 0] + 1j * reference[:, 1]
    factor = np.vdot(xy[:count], ref[:count]) / np.vdot(xy[:count], xy[:count])
    if not np.isfinite(factor) or abs(factor) < 1e-10:
        raise Issue("survey_degenerate")
    shift = complex(*end[:2]) - factor * complex(*start[:2])
    dh = float(end[2] - start[2])
    fit = {
        "a": float(factor.real),
        "b": float(factor.imag),
        "scale": float(abs(factor)),
        "angle": float(np.angle(factor, deg=True)),
        "dh": dh,
        "translationE": float(shift.real),
        "translationN": float(shift.imag),
        "sourceOrigin": start[:2].tolist(),
        "targetOrigin": end[:2].tolist(),
    }
    residual = xy * factor - ref
    dz = src[:, 2] + dh - dst[:, 2]
    return fit, np.column_stack((residual.real, residual.imag, dz))


def verify_pairs(code: int, rows: list[PointPair], *, reference: bool) -> None:
    east = [r.ref_east if reference else r.east for r in rows]
    north = [r.ref_north if reference else r.north for r in rows]
    role = zh.SURVEY_REFERENCE_ROLE if reference else zh.SURVEY_SOURCE_ROLE
    zone = expected_prefix(code)
    try:
        # Keep inverse projection buffers bounded without changing the global fit.
        stride = io.DEFAULT_BUFFER_SIZE // np.dtype(np.float64).itemsize
        bad: set[int] = set()
        for start in range(0, len(east), stride):
            indices = invalid_locations(
                code, east[start : start + stride], north[start : start + stride]
            )
            bad.update(start + i for i in indices)
    except (Issue, ProjError) as exc:
        raise Issue("survey_extent") from exc
    if zone is not None:
        bad.update(i for i, e in enumerate(east) if e // 1_000_000 != zone)
    if not bad:
        return
    i = min(bad)
    problem = zh.SURVEY_OUT_OF_BOUNDS
    if zone and east[i] // 1_000_000 != zone:
        problem = zh.SURVEY_ZONE
    elif abs(east[i]) <= 180 and abs(north[i]) <= 90:
        problem = zh.SURVEY_BAD_UNIT
    if zone is None or north[i] // 1_000_000 == zone:
        try:
            check_locations(code, [north[i]], [east[i]])
        except (Issue, ProjError):
            pass
        else:
            problem = zh.SURVEY_SWAPPED
    prefix = zh.SURVEY_EXTENT_COUNT.format(role=role, count=len(bad))
    row = rows[i]
    location = zh.SURVEY_EXTENT_LOCATION.format(
        line=row.line,
        point=zh.SURVEY_POINT_KIND[row.role],
        name=row.name,
        columns=row.reference_columns if reference else row.source_columns,
    )
    raise CoordinateIssue(
        "survey_extent", prefix + location + problem.format(role=role, code=code, zone=zone)
    )


def survey(q: SurveyQuery | HelmertQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    if len(files) != 1 or not files[0].name.lower().endswith(".csv"):
        raise Issue("survey_header")
    step(0)
    f = files[0]
    decoded = decode_table(f)
    rows, encoding, mapping = pair_table(f, decoded)
    code = q.epsg or f.source_epsg
    if code is None:
        raise CsvChoice("source_epsg", f.name, {})
    if q.epsg and f.source_epsg and q.epsg != f.source_epsg:
        raise Issue("survey_extent")
    if len(rows) < 6:
        raise Issue("survey_count")
    if code in (4490, 4326, 3857):
        raise Issue("survey_extent")
    spatial = q if isinstance(q, HelmertQuery) else None
    problems = []
    for target, reference in ((code, False), (spatial.target_epsg if spatial else code, True)):
        try:
            verify_pairs(target, rows, reference=reference)
        except CoordinateIssue as exc:
            problems.append(exc.notice)
    if problems:
        return Reply(error="survey_extent", notices=problems)
    if q.datum and f.height_datum and q.datum != f.height_datum:
        raise Issue("survey_references")
    datum = q.datum or f.height_datum
    if not datum:
        raise CsvChoice("height_datum", f.name, zh.SURVEY_DATUMS)
    step(1)
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            fit, stats, summary, hull = solve(rows, spatial)
    except (np.linalg.LinAlgError, FloatingPointError) as exc:
        raise Issue("survey_degenerate") from exc
    except ProjError as exc:
        raise Issue("survey_extent") from exc
    step(2)
    stats.update(review_positions(rows, stats, summary, hull))
    review_residuals(stats, summary, spatial=spatial is not None)
    if spatial:
        try:
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                review_spatial(rows, spatial, fit, stats, summary)
        except (np.linalg.LinAlgError, FloatingPointError, ProjError) as exc:
            raise Issue("survey_review") from exc
    else:
        review_plane(rows, fit, summary)
    notes = [
        zh.SURVEY_LOAD.format(name=f.name, encoding=encoding.upper(), epsg=code, datum=datum),
        zh.SURVEY_METHOD,
    ]
    if spatial:
        notes[0] = zh.HELMERT_LOAD.format(name=f.name, encoding=encoding.upper())
        notes[1] = zh.HELMERT_NOTE.format(method=zh.HELMERT_METHODS[spatial.variant])
        notes.append(
            zh.HELMERT_CRS.format(
                source=code,
                target=spatial.target_epsg,
                a=helmert.frame(code),
                b=helmert.frame(spatial.target_epsg),
            )
        )
        notes.append(zh.spatial_scope(stats["outside"], stats["spaceOutside"]))
        notes.append(zh.SURVEY_SPACE_VERIFIED)
    else:
        notes.append(zh.SURVEY_PLANE_VERIFIED)
    notes[0] += alternate_reading(f, encoding, decoded[1])
    notes.append(zh.PAIR_COLUMNS.format(**mapping))
    notes.append(zh.SURVEY_REVIEWED.format(**stats))
    if stats["outside"]:
        notes.append(zh.survey_outside(count=stats["outside"], distance=stats["maxOutside"]))
    demo = survey_example(rows)
    if demo:
        notes.insert(0, zh.SURVEY_EXAMPLE)
    return Reply(
        outcome="changed",
        notices=notes,
        result={
            "analysis": "survey",
            "exampleChecked": True,
            **({} if spatial else {"residualFormat": "scalar", "roleFormat": "exact"}),
            "inputColumns": mapping,
            "pairReading": pair_reading(f, decoded),
            "demo": demo,
            "crs": code,
            "mode": "explore",
            "count": len(rows),
            "rows": summary,
            "fit": fit,
            "stats": stats,
            "hull": hull,
            "query": spatial.model_dump()
            if spatial
            else {"title": q.title, "epsg": code, "datum": datum},
        },
    )
