"""Read common-point tables without selecting a fit or assuming a datum."""

import io
from collections.abc import Callable
from itertools import islice

import numpy as np
from sa_spec import zh
from sa_spec.models import CoordinateIssue, File, Issue, Json, Reply

from sa_data.csv_points import MAX_LINE, RowErrors, alternate_reading, pair_reading, read_line
from sa_data.survey import FIELDS, LEGACY, pair_table, prepare, survey_example, verify_pairs


def pair_header(text: str) -> bool:
    try:
        header = read_line(io.StringIO(text, newline="").readline(MAX_LINE + 1))
    except Issue as exc:
        raise Issue("csv_header") from exc
    names = {item.casefold() for item in header}
    return names in (set(FIELDS), set(LEGACY)) or (
        "role" in names
        and bool(names.intersection({"ref_e", "ref_n", "ref_h", "ref_x", "ref_y", "ref_z"}))
    )


def pair_layer(file: File, decoded: tuple[str, str], *, examples: bool = False) -> Json:
    rows, encoding, mapping = pair_table(file, decoded)
    count = sum(r.role == "control" for r in rows)
    info: Json = {
        "name": file.name,
        "format": "survey",
        "inputColumns": mapping,
        "pairReading": pair_reading(file, decoded),
        "count": len(rows),
        "encoding": encoding.upper(),
        "controls": count,
        "checks": len(rows) - count,
        "issues": [],
    }
    if survey_example(rows):
        info.update(demo=True, notes=[zh.SURVEY_EXAMPLE])
    if examples:
        info["fields"] = read_line(io.StringIO(decoded[1], newline="").readline(MAX_LINE + 1))
        info["examples"] = [
            {
                "id": r.name,
                "line": r.line,
                "role": r.role,
                "source": {"east": r.east, "north": r.north, "height": r.height},
                "reference": {"east": r.ref_east, "north": r.ref_north, "height": r.ref_height},
            }
            for role in ("control", "check")
            for r in islice((p for p in rows if p.role == role), 2)
        ]
    if rows:
        for key, vertical, values in (
            ("bounds", "heightRange", ((r.east, r.north, r.height) for r in rows)),
            (
                "referenceBounds",
                "referenceHeightRange",
                ((r.ref_east, r.ref_north, r.ref_height) for r in rows),
            ),
        ):
            east, north, height = zip(*values, strict=True)
            info[key] = [min(east), min(north), max(east), max(north)]
            info[vertical] = [min(height), max(height)]
    try:
        if file.source_epsg:
            if file.source_epsg in (4326, 4490, 3857):
                raise Issue("survey_extent")
            verify_pairs(file.source_epsg, rows, reference=False)
            info["crs"] = file.source_epsg
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            prepare(rows)
    except CoordinateIssue as exc:
        info["issues"].append(str(exc))
        info["detail"] = exc.notice
    except Issue as exc:
        info["issues"].append(str(exc))
    except (np.linalg.LinAlgError, FloatingPointError):
        info["issues"].append("survey_degenerate")
    return info


def pair_extents(layer: Json) -> list[str]:
    lines = []
    for key, vertical, role in (
        ("bounds", "heightRange", zh.PAIR_SOURCE),
        ("referenceBounds", "referenceHeightRange", zh.PAIR_REFERENCE),
    ):
        if key in layer:
            values = [*layer[key], *layer[vertical]]
            lines.append(zh.PAIR_EXTENT.format(*(format(v, ".12g") for v in values), role=role))
    return lines


def inspect_pairs(file: File, decoded: tuple[str, str], step: Callable[[int], None]) -> Reply:
    step(0)
    try:
        layer = pair_layer(file, decoded, examples=True)
    except RowErrors as exc:
        return Reply(error="survey_rows", notices=exc.notices)
    step(1)
    issues = layer["issues"]
    notes = [zh.PAIR_CODING.format(**layer) + alternate_reading(file, *decoded)]
    notes.extend(pair_extents(layer))
    scope = zh.PAIR_SOURCE_ONLY if layer.get("crs") else zh.PAIR_UNKNOWN
    notes.append(scope)
    if issues:
        summary = zh.ERRORS[issues[0]]
        notes.append(layer.get("detail", summary))
    else:
        summary = zh.PAIR_CHECKED.format(**layer, scope=scope)
    if layer.get("demo"):
        summary = zh.SURVEY_EXAMPLE + summary
    return Reply(
        outcome="unchanged",
        result={"layers": [layer], "issues": issues, "summary": summary},
        notices=notes,
    )
