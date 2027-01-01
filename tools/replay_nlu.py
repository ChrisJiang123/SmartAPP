"""Replay external JSONL cases without writing their prompts, files or answers to disk."""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from sa_agent.intent import parse
from sa_data.formats import unique_object
from sa_spec.models import Issue, Json
from sa_tools.registry import validate

ROUTES = {
    "raster_zonal": ("change", "rs.zonal"),
    "survey": ("survey", "survey.fit"),
    "vector": ("buffer", "gis.buffer"),
    "raster": ("change", "rs.change"),
    "raster_ndvi": ("ndvi", "rs.ndvi"),
}


def same_value(a: object, b: object) -> bool:
    # JSON true/false are not numeric labels. A physical value may be an integer
    # in the fixture and a float after model validation.
    if type(a) in (int, float) and type(b) in (int, float):
        return a == b
    return type(a) is type(b) and a == b


def assess(case: Json) -> str:
    expected = case["expect"]
    behavior = expected["behavior"]
    if behavior == "block":
        try:
            parse(case["ask"], None, True)
        except Issue:
            return "rejected"
        return "missed_block"
    route = ROUTES.get(expected["goal"])
    if route is None or not expected.get("values"):
        return "uncovered"
    action, command = route
    try:
        initial = parse(case["ask"], None, True)
        prompt = {"buffer": "ask_grid", "change": "ask_zonal"}.get(action) if behavior == "ask" else None
        waiting = bool(prompt)
        if initial.action != (prompt or action):
            return "wrong_action"
        fields = expected["values"]
        values = initial.query
        if not waiting:
            validate(command, values)
        if behavior == "ask":
            if set(fields) - set(values) != set(expected["missing"]):
                return "wrong_missing"
            if any(k in values and not same_value(values[k], v) for k, v in fields.items()):
                return "wrong_value"
            followup = parse(
                case["followup"],
                {("bufferRequest" if action == "buffer" else "zonalPending"): values}
                if waiting
                else None,
                False,
            )
            if followup.action != action:
                return "wrong_action"
            values = values | followup.query
            validate(command, values)
        elif behavior != "plan":
            return "uncovered"
        # A request naming the two sensor codes is distinct from an explicit pair of indices.
        known = {"named_pair"} if action == "ndvi" else set()
        if action == "buffer":
            if values.get("unit") != "m" or values.get("side") != "all":
                return "wrong_value"
            if bool(expected.get("sources")) != bool(values.get("shared_crs")):
                return "wrong_source"
            if values.get("sites_format") != expected.get("sites_format"):
                return "wrong_format"
            if bool(values.get("export_uncovered")) != (
                expected.get("extra_output") == "uncovered.gpkg"
            ):
                return "wrong_output"
            known = {
                "unit",
                "side",
                "title",
                "site_label",
                "shared_crs",
                "sites_format",
                "export_uncovered",
            }
        if set(values) - set(fields) - known:
            return "extra_value"
        if any(k not in values or not same_value(values[k], v) for k, v in fields.items()):
            return "wrong_value"
        return "matched"
    except Issue:
        return "rejected_valid"


def replay(lines: Iterable[str]) -> Json:
    seen: set[str] = set()
    counts: Counter[str] = Counter()
    groups: dict[str, Counter[str]] = {}
    failed: list[int] = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        item = json.loads(line, object_pairs_hook=unique_object)
        key = item["id"]
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError
        seen.add(key)
        outcome = assess(item)
        counts[outcome] += 1
        goal = item["expect"].get("goal")
        category = (
            goal if goal in ROUTES else "negative" if item["expect"]["behavior"] == "block" else "other"
        )
        groups.setdefault(category, Counter())[outcome] += 1
        if outcome not in ("matched", "rejected", "uncovered"):
            failed.append(number)
    if not seen:
        raise ValueError
    return {"total": len(seen), "counts": dict(counts), "groups": groups, "failedLines": failed}


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cases", type=Path, help="External UTF-8 JSONL, or - for standard input")
    cli.add_argument("--require-all", action="store_true", help="Fail if any task family is uncovered")
    cli.add_argument(
        "--drafts",
        action="store_true",
        help="Include anonymous task drafts in the report without changing the backlog",
    )
    args = cli.parse_args()
    try:
        if str(args.cases) == "-":
            report = replay(line.decode("utf-8-sig") for line in sys.stdin.buffer)
        else:
            with args.cases.open(encoding="utf-8-sig") as stream:
                report = replay(stream)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print("输入无效。请核对 UTF-8 JSONL 格式、题目编号和预期字段。", file=sys.stderr)
        return 2
    if args.drafts:
        from yaml import YAMLError

        from tools.check_spec import BACKLOG, load_yaml
        from tools.nlu_drafts import drafts

        try:
            existing = [item["id"] for item in load_yaml(BACKLOG)["tasks"]]
            report["drafts"] = drafts(report["counts"], existing)
        except (OSError, ValueError, KeyError, TypeError, YAMLError):
            print("无法生成草稿。请检查本机任务清单和分类统计。", file=sys.stderr)
            return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report["failedLines"] or (args.require_all and report["counts"].get("uncovered"))))


if __name__ == "__main__":
    sys.exit(main())
