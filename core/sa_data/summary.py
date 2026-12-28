"""Read-only attachment overview. No dataset, conversation, or answer is created."""

import io
from collections.abc import Callable
from pathlib import PurePath

from sa_spec import zh
from sa_spec.models import MAX_FILES, File, Issue, Json, Reply, Strict

from sa_data.bands import open_scene
from sa_data.csv_points import CsvChoice, RowErrors, convert, decode_table, read_line
from sa_data.inspect import examine
from sa_data.ndvi import grid
from sa_data.shp import SUFFIXES, EncodingChoice, normalize
from sa_data.survey import FIELDS, LEGACY, read_pairs


def group_files(files: list[File]) -> list[tuple[str, list[File]]]:
    if not 1 <= len(files) <= MAX_FILES:
        raise Issue("missing" if not files else "zip_limit")
    out: list[tuple[str, list[File]]] = []
    shape: dict[str, list[File]] = {}
    for file in files:
        path = PurePath(file.name)
        ext = path.suffix.lower()
        if ext in SUFFIXES:
            key = path.stem.casefold()
            if key not in shape:
                shape[key] = []
                out.append(("shp", shape[key]))
            shape[key].append(file)
        else:
            out.append(
                (
                    {
                        ".tif": "tiff",
                        ".tiff": "tiff",
                        ".json": "geojson",
                        ".geojson": "geojson",
                        ".csv": "csv",
                    }.get(ext, "unknown"),
                    [file],
                )
            )
    return out


def inspect_table(file: File, report: Json) -> File | None:
    encoding, text = decode_table(file)
    report["encoding"] = encoding.upper()
    fields = {s.casefold() for s in read_line(io.StringIO(text, newline="").readline())}
    if fields not in (set(FIELDS), set(LEGACY)):
        return convert(file)[0]
    report["format"] = "survey"
    pairs, _ = read_pairs(file)
    east = [r.east for r in pairs]
    north = [r.north for r in pairs]
    count = sum(r.role == "control" for r in pairs)
    checks = len(pairs) - count
    report.update(count=len(pairs), controls=count, checks=checks)
    if pairs:
        report["bounds"] = [min(east), min(north), max(east), max(north)]
    if min(count, checks) < 3:
        report["issues"].append("survey_count")
    return None


def inspect_group(kind: str, files: list[File]) -> Json:
    file = files[0]
    out: Json = {"name": file.name, "format": kind, "issues": []}
    try:
        if kind == "unknown":
            raise Issue("format_unknown")
        if kind == "tiff":
            # Dropping a file should never decompress a whole scene.
            with open_scene(files) as (_, page, _mask):
                out.update(count=page.samplesperpixel, width=page.imagewidth, height=page.imagelength)
                frame = grid(page)
                out.update(crs=frame.code, bounds=frame.extent)
        else:
            if kind == "shp":
                layers, notes = normalize(files)
                file = layers[0]
                out["notes"] = notes
            elif kind == "csv":
                converted = inspect_table(file, out)
                if converted is None:
                    return out
                file = converted
            out.update(examine(file))
    except CsvChoice as exc:
        out["issues"].append(
            {"source_epsg": "csv_source", "xy_order": "csv_axes", "codec": "csv_encoding"}[
                exc.choice["kind"]
            ]
        )
    except RowErrors as exc:
        out["issues"].append("survey_rows" if out["format"] == "survey" else "csv_rows")
        out["detail"] = exc.notices[0]
    except EncodingChoice:
        out["issues"].append("encoding_choice")
    except Issue as exc:
        out["issues"].append(str(exc))
    return out


def describe(layer: Json) -> str:
    label = zh.ATTACHMENT_TYPES[layer["format"]]
    parts = [label]
    if "count" in layer:
        if layer["format"] == "tiff":
            parts.append(zh.ATTACHMENT_RASTER.format(**layer))
        elif layer["format"] == "survey":
            parts.append(zh.ATTACHMENT_PAIRS.format(**layer))
        else:
            kinds = "/".join(zh.GEOMETRY_NAMES[v] for v in layer["kinds"])
            parts.append(zh.ATTACHMENT_VECTOR.format(kinds=kinds, count=layer["count"]))
    if layer.get("assumed"):
        parts.append(zh.ATTACHMENT_ASSUMED)
    elif "crs" in layer:
        parts.append("EPSG:" + str(layer["crs"]))
    if "bounds" in layer:
        parts.append(zh.ATTACHMENT_BOUNDS.format(*[format(c, ".10g") for c in layer["bounds"]]))
    if layer.get("detail") or layer["issues"]:
        parts.append(layer.get("detail") or zh.ERRORS[layer["issues"][0]])
    return " · ".join(parts)


def summarize(_: Strict, files: list[File], step: Callable[[int], None]) -> Reply:
    step(0)
    layers = [inspect_group(kind, batch) for kind, batch in group_files(files)]
    step(1)
    for layer in layers:
        layer["summary"] = describe(layer)
    issues = list(dict.fromkeys(code for layer in layers for code in layer["issues"]))
    return Reply(
        outcome="unchanged",
        result={
            "layers": layers,
            "issues": issues,
            "summary": "。".join(layer["summary"].rstrip("。") for layer in layers) + "。",
        },
    )
