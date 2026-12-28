"""Non-mutating checks shared with the spatial commands."""

import json
from collections.abc import Callable

import shapely as sh  # type: ignore[import-untyped]
from pyproj.exceptions import ProjError
from sa_crs.plane import to_geo
from sa_spec import zh
from sa_spec.models import CoordinateIssue, File, Issue, Json, Reply, Strict
from shapely.errors import GEOSException  # type: ignore[import-untyped]

from sa_data.parcels import check_source, overlaps, parse


def examine(file: File) -> Json:
    report: Json = {"name": file.name, "issues": []}
    issues: list[str] = report["issues"]
    try:
        layer = parse(file)
        bounds = [float(x) for x in sh.total_bounds(layer.items)]
        report.update(
            count=len(layer.items),
            crs=layer.code,
            assumed=layer.assumed,
            kinds=sorted({g.geom_type for g in layer.items}),
            bounds=bounds,
        )
        if len(set(layer.keys)) != len(layer.keys):
            issues.append("duplicate")
        fields = [row.get("properties") for row in json.loads(file.content.lstrip("\ufeff"))["features"]]
        if any(not isinstance(p, dict) for p in fields) or any(
            p.keys() != fields[0].keys() for p in fields
        ):
            issues.append("fields")
        if any(
            p is None or any(v is None or v == "" for v in p.values())
            for p in fields
            if isinstance(p, dict) or p is None
        ):
            issues.append("nulls")
        if all("Polygon" in kind for kind in report["kinds"]) and overlaps(layer.items):
            issues.append("overlap")
        check_source(layer)
    except CoordinateIssue as exc:
        issues.extend(["crs", str(exc)])
        report["detail"] = exc.notice
    except Issue as exc:
        issues.append(str(exc))
    except ProjError:
        issues.append("crs")
    except (GEOSException, ArithmeticError, ValueError):
        issues.append("geometry")
    return report


def inspect(_: Strict, files: list[File], step: Callable[[int], None]) -> Reply:
    if not files:
        raise Issue("missing")
    step(0)
    layers = [examine(f) for f in files]
    step(1)
    issues = list(dict.fromkeys(code for layer in layers for code in layer["issues"]))
    if len({to_geo(l["crs"]) for l in layers if "crs" in l}) > 1 and "crs" not in issues:
        issues.append("crs")
    notes = []
    for layer in layers:
        prefix = layer["name"]
        if "crs" in layer:
            prefix += zh.LAYER.format(
                count=layer["count"],
                code=layer["crs"],
                kinds="/".join(layer["kinds"]),
                bounds=", ".join(format(c, ".10g") for c in layer["bounds"]),
            )
        notes.append(prefix)
        if layer.get("assumed"):
            notes.append(zh.ASSUMPTION)
        if "detail" in layer:
            notes.append(layer["detail"])
        notes.extend(zh.ERRORS[c] for c in layer["issues"] if c != "crs" or "detail" not in layer)
    return Reply(
        outcome="unchanged",
        result={"issues": issues, "layers": layers},
        notices=list(dict.fromkeys(notes)),
    )
