"""Read selected input and expected-value literals from pinned backend tests."""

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


SCOPE_DIGESTS = {
    "crs_roles": "21072db0e2cf665901af90f5d4164ba5948f9d2a2c96b944227f5e2b2bef1255",
    "plan_constraints": "89c03f67e7f0206dba563cb9bebc1ebcfb1f030cbc787b47a558e5e9c6bfcec3",
    "survey_declarations": "baad3efb300fbc58dd18f8b0579bac050792a4e96895a0759f6b3b3cbd3e63f6",
    "zonal_plan": "de70f8aa25740c3ac8241514ccedb138d207762ba14db709c8eabf856a57e103",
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
        # The zonal cases substitute a single fragment of a fixed sentence.
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "replace"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "TEXT"
            and not node.keywords
            and len(node.args) == 2
            and all(isinstance(x, ast.Constant) and isinstance(x.value, str) for x in node.args)
        ):
            template = self.constants.get("TEXT")
            old, new = (self.value(arg, seen) for arg in node.args)
            if (
                isinstance(template, ast.Constant)
                and isinstance(template.value, str)
                and old
                and template.value.count(old) == 1
            ):
                return template.value.replace(old, new)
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
    explain: tuple[str, ...] = ()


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
        except Issue as issue:
            notice = getattr(issue, "notice", "")
            if row.action is None and all(word in notice for word in row.explain):
                total.refused += 1
                continue
        else:
            if row.action is None and not row.explain and plan.action in {"ask_grid", "ask_change"}:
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


def scopes(tables: dict[str, PromptTable]) -> Iterator[Case]:
    table = tables["crs_roles"]
    name = "test_named_pair"
    for i, text in enumerate(table.cases(name, "text"), 1):
        yield Case(f"{name}[{i}]", text, "buffer", {"source": 4490, "epsg": 4547, "radius": 100})
    name = "test_invalid_or_missing_roles_do_not_produce_plan"
    for i, codes in enumerate(table.cases(name, "codes"), 1):
        yield Case(f"{name}[{i}]", codes + "，学校100米缓冲区")

    table = tables["plan_constraints"]
    name = "test_K07_03_conflicts_explain_the_unsupported_requirement"
    for i, (text, term, reason) in enumerate(table.cases(name, "text,term,reason"), 1):
        yield Case(f"{name}[{i}]", text, explain=(term, reason))
    name = "test_K07_03_similar_but_supported_terms_are_preserved"
    expected: dict[str, tuple[str, dict[str, object]]] = {
        "raster": ("change", {"band": 2, "threshold": 4}),
        "raster_zonal": ("change", {"band": 2, "threshold": 4, "source": 4547}),
        "vector": ("buffer", {"radius": 300}),
        "survey": ("survey", {"epsg": 4547, "datum": "椭球高"}),
    }
    for i, (text, goal) in enumerate(table.cases(name, "text,goal"), 1):
        yield Case(f"{name}[{i}]", text, *expected[goal])
    name = "test_K07_03_band_before_role_preserves_layer_and_source"
    for i, link in enumerate(table.cases(name, "link"), 1):
        yield Case(
            f"{name}[{i}]",
            f"计算 NDVI，第 5 波段{link}近红外，第 2 波段{link}红光。",
            "ndvi",
            {"red_band": 2, "nir_band": 5},
        )
    name = "test_K07_03_recognized_phrases_do_not_hide_other_constraints"
    for i, text in enumerate(table.cases(name, "text"), 1):
        yield Case(f"{name}[{i}]", text)

    table = tables["survey_declarations"]
    start = table.constant("GOAL") + "，"
    for group in ("CONVERSIONS", "UNSUPPORTED"):
        for i, phrase in enumerate(table.constant(group), 1):
            yield Case(f"survey_declarations.{group}[{i}]", start + phrase + "。")
    name = "test_no_partial_projection_or_stale_form"
    for i, codes in enumerate(table.cases(name, "codes"), 1):
        for j, suffix in enumerate(table.cases(name, "suffix"), 1):
            yield Case(f"{name}[{i},{j}]", start + codes + suffix + "。")

    table = tables["zonal_plan"]
    base = table.constant("TEXT")
    yield Case(
        "test_zonal_plan_binds_inputs_method_and_outputs",
        base,
        "change",
        {"source": 4547, "band": 1, "threshold": 20},
    )
    name = "test_missing_or_unsupported_scope_never_compiles"
    for i, text in enumerate(table.cases(name, "text"), 1):
        yield Case(f"{name}[{i}]", text)
    for name in (
        "test_parcel_source_requires_metric_projection_even_after_adjustment",
        "test_parcel_source_will_not_coerce_or_truncate_a_number",
    ):
        for i, code in enumerate(table.cases(name, "code"), 1):
            yield Case(f"{name}[{i}]", base.replace("４５４７", code))


def main() -> int:
    parser = argparse.ArgumentParser(description="核对归档中的参数、坐标角色和计算范围")
    parser.add_argument("--archive", type=Path, required=True)
    args = parser.parse_args()
    tables = {
        stem: PromptTable(read_blob(args.archive, f"test_{stem}.py"), digest)
        for stem, digest in (DIGESTS | SCOPE_DIGESTS).items()
    }
    summary = compare([*prompts(tables), *scopes(tables)])
    print(
        f"数值相符 {summary.matched}，拒绝 {summary.refused}，追问 {summary.questions}，差异 {len(summary.differences)}。仅核对首次解析和可执行性。"
    )
    for item in summary.differences:
        print(item)
    return int(bool(summary.differences))


if __name__ == "__main__":
    raise SystemExit(main())
