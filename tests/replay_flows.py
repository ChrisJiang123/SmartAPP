"""End-to-end local checks with synthetic attachments and an external JSONL prompt set."""

import argparse
import base64
import collections
import io
import json
import re
import tempfile
from pathlib import Path

import numpy as np
import tifffile as tif
from pyproj import Transformer
from sa_agent.work import Service
from sa_spec.models import File, Issue
from sa_spec.provenance import resolved_params, verify_origins
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_csv_points import table
from test_gis import layer
from test_service import ready
from test_survey import survey_points

from tools.replay_nlu import replay, same_value


def vector(q, e):
    src = q["source"]
    tgt = q["epsg"]
    e0, n0 = (500000, 3320000) if tgt != 3857 else (12690422, 3503549)
    to = Transformer.from_crs(tgt, src, always_xy=True)
    coords = [
        list(to.transform(e0 + a, n0 + b))
        for a, b in [(0, -35), (100, -35), (100, 35), (0, 35), (0, -35)]
    ]
    x, y = to.transform(e0, n0)
    target = layer("目标对象", "Point", [[x, y]], src)
    if e.get("sites_format") == "csv":
        header = "lon,lat" if src in (4326, 4490) else "E,N"
        target = table(f"id,{header},EPSG\nP1,{x},{y},{src}")
    target.name = "目标对象" + Path(target.name).suffix
    return [target, layer("地块", "Polygon", [[coords]], src)]


def image(source, name, d):
    raw = io.BytesIO()
    values = np.zeros((6, 8, 12), dtype="float64")
    for i in range(12):
        values[:, :, i] = 10 + i + d
    tif.imwrite(
        raw,
        values,
        planarconfig="contig",
        photometric="minisblack",
        metadata=None,
        extratags=[
            (33550, "d", 3, (10.0, 10.0, 0.0), False),
            (33922, "d", 6, (0.0, 0.0, 0.0, 500000.0, 3321000.0, 0.0), False),
            (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, source), False),
        ],
    )
    return File(name=name + ".tif", content=base64.b64encode(raw.getvalue()).decode())


def make(e):
    if e["behavior"] == "block":
        return []
    g = e["goal"]
    q = e["values"]
    if g == "survey":
        return [table(survey_points())]
    if g == "vector":
        return vector(q, e)
    code = q.get("source", 4547)
    first = image(code, "前期", 0)
    if g == "raster_ndvi":
        return [first]
    files = [first, image(code, "后期", 50)]
    if g == "raster_zonal":
        ring = [
            [500000, 3321000],
            [500080, 3321000],
            [500080, 3320940],
            [500000, 3320940],
            [500000, 3321000],
        ]
        files.append(layer("地块", "Polygon", [[ring]], code))
    return files


def check_context(expected, result, counters):
    # Archive cases give extra expectations outside the scalar answer map.
    # A task noun is only checked for verbatim attribution, not treated as a label.
    wanted = {}
    if expected.get("sites_format"):
        wanted["sites_format"] = expected["sites_format"]
    if expected.get("extra_output") == "uncovered.gpkg":
        wanted["export_uncovered"] = True
    if expected.get("sources") == {"epsg": "共用投影约定", "source": "共用投影约定"}:
        wanted["shared_crs"] = True
    records = result.get("origins", {})
    keys = set(wanted)
    keys.update(
        k for k, v in records.items() if k not in expected["values"] and v.get("source") == "user"
    )
    if "site_label" in result["query"] and result["query"]["site_label"] is not None:
        keys.add("site_label")
    valid = True
    for key in sorted(keys):
        record = records.get(key, {})
        label = key == "site_label" and expected["goal"] == "vector"
        bands = key == "named_pair" and expected["goal"] == "raster_ndvi"
        target = record.get("quote") if label else wanted.get(key)
        if bands:
            quote = str(record.get("quote", "")).upper()
            if set(re.findall(r"(?<![A-Z0-9])B0[48](?![A-Z0-9])", quote)) == {"B04", "B08"}:
                target = True
        if (
            target is not None
            and (not label or (isinstance(target, str) and target.strip()))
            and record.get("source") == "user"
            and same_value(record.get("value"), target)
            and same_value(result["query"].get(key), target)
        ):
            counters["labelQuotes" if label else "bandQuotes" if bands else "contextMatched"] += 1
        else:
            counters["contextMismatch"] += 1
            valid = False
    return valid


def check_fields(expected, result, counters):
    ok = True
    for key, value in expected["values"].items():
        exact = key in result["query"] and same_value(value, result["query"][key])
        evidence = result.get("origins", {}).get(key, {})
        given = evidence.get("source") == "user"
        counters["matched" if exact else "mismatched"] += 1
        counters["explicit" if given else "notExplicit"] += 1
        if key in expected.get("missing", []):
            supplied = evidence.get("turn") == 2
            counters["followup" if supplied else "premature"] += 1
            ok = ok and supplied
        ok = ok and exact and given
    if expected.get("goal"):
        ok = check_context(expected, result, counters) and ok
    return ok


def check_assumptions(expected, records, counters):
    # Only allowances in this replay contract count. Adding a new default
    # requires an independent reference instead of trusting the parser again.
    neutral = {}
    if expected["goal"] == "vector":
        neutral = {"unit": ("m", "metric"), "side": ("all", "noSideFilter")}
        if not expected.get("sources"):
            neutral["shared_crs"] = (False, "separateCrs")
        if not expected.get("extra_output"):
            neutral["export_uncovered"] = (False, "noExtraFile")
    ok = True
    for key, record in records.items():
        if record.get("source") == "user":
            continue
        valid = (
            record.get("source") == "default"
            and key not in expected["values"]
            and isinstance(record.get("reason"), str)
            and bool(record["reason"].strip())
        )
        if valid and key == "title" and isinstance(record.get("value"), str) and record["value"].strip():
            counters["titles"] += 1
        elif valid and key in neutral and same_value(neutral[key][0], record.get("value")):
            counters[neutral[key][1]] += 1
        else:
            counters["unsupported"] += 1
            ok = False
    return ok


def one(r, app, origins=None, fields=None, assumptions=None):
    e = r["expect"]
    k = app.db.create()
    files = make(e)
    app.submit(k, r["ask"], files)
    state = ready(app, k)
    if e["behavior"] == "block":
        return "blocked" if not state["current"] and not state["pending"] else "bad-block"
    if e["behavior"] == "ask":
        if state["current"] or not state["pending"]:
            return "no-question"
        app.submit(k, r["followup"], [])
        state = ready(app, k)
    c = state["current"]
    q = e["values"]
    if not c:
        return "no-result"
    if fields is not None and not check_fields(e, c, fields):
        return "field-diff"
    if any(k not in c["query"] or not same_value(c["query"][k], v) for k, v in q.items()):
        return "wrong-params"
    if origins is not None or assumptions is not None:
        records = c.get("origins", {})
        try:
            verify_origins(records, resolved_params(c), state["entries"])
        except Issue:
            return "invalid-origin"
        if origins is not None:
            origins.update(v["source"] for v in records.values())
        if assumptions is not None and not check_assumptions(e, records, assumptions):
            return "unsupported-assumption"
        if any(v["source"] == "unknown" for v in records.values()):
            return "missing-origin"
    g = e["goal"]
    if g == "survey" and (c["stats"]["checkRmse"] > 1e-9 or c["stats"]["checkHeight"] > 1e-9):
        return "survey-diff"
    if g == "vector" and (
        not 0 < c["covered"] <= c["area"] or bool(e.get("extra_output")) != bool(c.get("gpkgId"))
    ):
        return "buffer-diff"
    if g == "raster" and c["stats"]["changed"] != 48:
        return "change-diff"
    if g == "raster_zonal" and c["zonal"]["rows"][0]["changed"] != 48:
        return "zonal-diff"
    if g == "raster_ndvi":
        expected = (q["nir_band"] - q["red_band"]) / (18 + q["nir_band"] + q["red_band"])
        if abs(expected - c["stats"]["mean"]) > 1e-12:
            return "ndvi-diff"
    return "completed"


def quality(total, counts, origins, fields, defaults):
    # K07-03. Quote checks are not independent answers. Report a pass only
    # when every submission also passes the stricter per-case replay checks.
    matched = fields["matched"] + fields["contextMatched"]
    labeled = matched + fields["mismatched"]
    quotes = fields["labelQuotes"] + fields["bandQuotes"]
    explained = sum(
        defaults[k] for k in ("titles", "metric", "noSideFilter", "separateCrs", "noExtraFile")
    )
    classified = explained + matched + quotes
    unexpected = defaults["unsupported"] + max(
        0, sum(origins.values()) - classified - defaults["unsupported"]
    )
    complete = (
        counts["completed"] > 0
        and counts["completed"] + counts["blocked"] == total
        and origins["user"] == matched + quotes
        and origins["default"] == explained
        and sum(origins.values()) == classified
        and fields["matched"] == fields["explicit"]
        and not any(fields[k] for k in ("contextMismatch", "premature", "notExplicit", "mismatched"))
    )
    return {
        "labeled": labeled,
        "matched": matched,
        "quotes": quotes,
        "classified": classified,
        "unexpected": unexpected,
        "passed": bool(
            complete
            and total >= 150
            and labeled
            and matched * 100 >= 95 * labeled
            and unexpected * 100 <= total
            and not defaults["unsupported"]
        ),
    }


def check_project(path, counts):
    db = Project(path)
    chats = db.chats()
    if len(chats) != sum(counts.values()):
        return False
    outcomes = collections.Counter()
    for chat in chats:
        report = execute("project.audit", {}, [], workspace=ProjectRef(db.path, chat["id"]))
        versions = report.result.get("versions")
        if report.error or versions not in (0, 1) or versions != int(bool(chat["head"])):
            return False
        outcomes["completed" if versions else "blocked"] += 1
    return outcomes == counts


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cases", type=Path)
    cli.add_argument("--project", type=Path)
    args = cli.parse_args()
    try:
        dest = args.project
        if dest and (dest.suffix != ".smartapp" or dest.exists() or dest.is_symlink()):
            raise ValueError
        lines = args.cases.read_text(encoding="utf-8-sig").splitlines()
        first = replay(lines)
        if first["failedLines"] or first["counts"].get("uncovered"):
            print(json.dumps(first, ensure_ascii=False))
            return 1
        counts = collections.Counter()
        origins = collections.Counter()
        fields = collections.Counter()
        assumptions = collections.Counter()
        failed = []
        followups = 0
        with tempfile.TemporaryDirectory(dir=dest.parent if dest else None) as tmp:
            path = Path(tmp) / "检查.smartapp"
            app = Service(Project(path))
            for i, line in enumerate(lines, 1):
                if not line.strip():
                    continue
                case = json.loads(line)
                outcome = one(case, app, origins, fields, assumptions)
                counts[outcome] += 1
                followups += int(case["expect"]["behavior"] == "ask")
                if outcome not in ("completed", "blocked"):
                    failed.append(i)
            if dest and not failed:
                if not check_project(path, counts) or dest.exists() or dest.is_symlink():
                    raise ValueError
                path.rename(dest)
        print(
            json.dumps(
                {
                    "total": first["total"],
                    "counts": counts,
                    "followups": followups,
                    "origins": origins,
                    "fields": fields,
                    "defaults": assumptions,
                    "t02Quality": quality(first["total"], counts, origins, fields, assumptions),
                    **({"reopened": sum(counts.values())} if dest and not failed else {}),
                    "failedLines": failed,
                }
            )
        )
        return int(bool(failed))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print("请核对外部指令集格式和样例所需参数。")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
