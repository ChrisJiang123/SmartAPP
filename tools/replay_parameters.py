"""Read selected input and expected-value literals from four pinned backend tests."""

import argparse
import ast
import hashlib
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root / "core"), str(root)]

from sa_agent.intent import parse
from sa_spec.models import Issue

from tools.replay_migrated import read_blob

DIGESTS = {
    "distance": "0a6f8c90e000842cce162822293eda378df966cb9f4c4b68899c0e93a3979327",
    "radius_declarations": "96bd1e2c3b9b0854b231114e26c1c9eff6efe666e7f488538fbda46195a217f5",
    "area_units": "b4b55fdacda15045a162c0820410a569c3877ffa925c2233883c1c23e7b07691",
    "pair_parameters": "2639ff7b86565d4aa3344e97bfa0f74d066ab0f95e846f3f4690be798034c45a",
}


class PromptTable:
    def __init__(self, raw: bytes, digest: str) -> None:
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("归档版本不一致")
        self.constants: dict[str, ast.expr] = {}
        self.parameters: dict[tuple[str, str], ast.expr] = {}
        for node in ast.parse(raw).body:
            if (
                isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
            ):
                self.constants[node.targets[0].id] = node.value
            if isinstance(node, ast.FunctionDef):
                for dec in node.decorator_list:
                    if (
                        not isinstance(dec, ast.Call)
                        or ast.unparse(dec.func) != "pytest.mark.parametrize"
                    ):
                        continue
                    names = ast.literal_eval(dec.args[0])
                    key = node.name, names if isinstance(names, str) else ",".join(names)
                    if key in self.parameters:
                        raise ValueError(key)
                    self.parameters[key] = dec.args[1]

    def value(self, node: ast.expr, seen: tuple[str, ...] = ()) -> Any:
        if isinstance(node, ast.Name) and node.id in self.constants and node.id not in seen:
            return self.value(self.constants[node.id], (*seen, node.id))
        if isinstance(node, (ast.Tuple, ast.List)):
            return tuple(self.value(item, seen) for item in node.elts)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = self.value(node.left, seen), self.value(node.right, seen)
            if isinstance(left, str) and isinstance(right, str):
                return left + right
        if isinstance(node, ast.Constant) and type(node.value) in (str, int, float):
            return node.value
        raise ValueError("无法读取归档参数")

    def cases(self, name: str, fields: str) -> tuple[Any, ...]:
        node = self.parameters.get((name, fields))
        if node is None or not isinstance(rows := self.value(node), tuple) or not rows:
            raise ValueError((name, fields))
        return rows

    def constant(self, name: str) -> Any:
        return self.value(self.constants[name])


@dataclass(frozen=True)
class Case:
    source: str
    prompt: str
    action: str | None = None
    values: dict[str, object] = field(default_factory=dict)


@dataclass
class Summary:
    matched: int = 0
    refused: int = 0
    questions: int = 0
    differences: list[str] = field(default_factory=list)


def compare(rows: Iterable[Case]) -> Summary:
    total = Summary()
    for row in rows:
        try:
            plan = parse(row.prompt, None, True)
        except Issue:
            if row.action is None:
                total.refused += 1
                continue
        else:
            if row.action is None and plan.action in {"ask_grid", "ask_change"}:
                total.questions += 1
                continue
            if plan.action == row.action and all(plan.query.get(k) == v for k, v in row.values.items()):
                total.matched += 1
                continue
        total.differences.append(row.source)
    return total


def prompts(tables: dict[str, PromptTable]) -> Iterator[Case]:
    table = tables["distance"]
    name = "test_chinese_distance_and_full_width_units"
    for i, (expression, metres) in enumerate(table.cases(name, "expression,metres"), 1):
        yield Case(
            f"{name}[{i}]",
            f"学校周边{expression}做缓冲区，统计地块覆盖面积。",
            "buffer",
            {"radius": metres},
        )
    name = "test_ambiguous_or_non_distance_quantities_never_use_a_suffix_or_default"
    for i, value in enumerate(table.cases(name, "value"), 1):
        yield Case(f"{name}[{i}]", f"学校周边{value}做缓冲区，统计覆盖面积。")
    name = "test_distance_not_used_as_raster_threshold_or_survey_tolerance"
    for i, text in enumerate(table.cases(name, "text"), 1):
        yield Case(f"{name}[{i}]", text)

    table = tables["radius_declarations"]
    goal, tail = table.constant("GOAL"), table.constant("TAIL")
    for group in ("DIMENSIONS", "UNKNOWN", "CONFLICTS", "OUTSIDE"):
        for i, phrase in enumerate(table.constant(group), 1):
            yield Case(f"radius_declarations.{group}[{i}]", f"{goal}，{phrase}，{tail}")

    table = tables["area_units"]
    name = "test_area_context_does_not_supply_a_radius"
    for i, (text, metres, unit) in enumerate(table.cases(name, "text,metres,unit"), 1):
        yield Case(f"{name}[{i}]", text, "buffer", {"radius": metres, "area_unit": unit})
    name = "test_no_area_radius_filter_or_unsupported_output"
    for i, text in enumerate(table.cases(name, "text"), 1):
        yield Case(f"{name}[{i}]", text)

    table = tables["pair_parameters"]
    name = "test_malformed_pair_never_uses_a_substring_or_old_values"
    for j, ending in enumerate(table.cases(name, "ending"), 1):
        for i, phrase in enumerate(table.cases(name, "fields"), 1):
            yield Case(f"{name}[{j},{i}]", table.constant("GOAL") + phrase + ending)
    name = "test_valid_decimals_and_limits_replay_unchanged"
    for j, ending in enumerate(table.cases(name, "ending"), 1):
        for i, (phrase, band, threshold) in enumerate(table.cases(name, "fields,band,threshold"), 1):
            values = {"band": band, "threshold": threshold}
            if ending == table.constant("PARCEL"):
                values["source"] = 4547
            yield Case(f"{name}[{j},{i}]", table.constant("GOAL") + phrase + ending, "change", values)


def main() -> int:
    parser = argparse.ArgumentParser(description="核对归档中的距离、面积和两期影像语句")
    parser.add_argument("--archive", type=Path, required=True)
    args = parser.parse_args()
    tables = {
        stem: PromptTable(read_blob(args.archive, f"test_{stem}.py"), digest)
        for stem, digest in DIGESTS.items()
    }
    summary = compare(prompts(tables))
    print(
        f"数值相符 {summary.matched}，拒绝 {summary.refused}，追问 {summary.questions}，差异 {len(summary.differences)}。仅核对首次解析和可执行性。"
    )
    for item in summary.differences:
        print(item)
    return int(bool(summary.differences))


if __name__ == "__main__":
    raise SystemExit(main())
