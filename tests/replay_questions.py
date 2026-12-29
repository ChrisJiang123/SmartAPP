"""Check original declarations and follow-ups with disposable, synthetic input files."""

import argparse
import tempfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from sa_agent.work import Service
from sa_spec.models import File, Json
from sa_tools.project import Project
from test_buffer_guide import layers
from test_csv_points import table
from test_lineage import run
from test_survey import sample

from tools.replay_parameters import PromptTable, read_blob

DIGESTS = {
    "survey_prompt": "c88039c948ddf668e9695951574cd71e938e79f0137e503d60dd261918a58c64",
    "survey_epsg": "02bf3c487e47f35613bdade32416c548f721d305b108d9eb77fa9e75a7a3db84",
    "crs_prompt": "7a04bbfac4bbbacfca388edf5dfd522da82bdecf5b8b8dde59575606b5b8be48",
}


@dataclass(frozen=True)
class Question:
    name: str
    kind: str
    text: str
    reply: str = ""
    expected: Json = field(default_factory=dict)
    missing: tuple[str, ...] = ()
    turns: dict[str, int] = field(default_factory=dict)

    def files(self) -> list[File]:
        if self.kind == "survey":
            return [sample()]
        inputs = layers()
        if self.kind == "csv":
            inputs[0] = table("id,经度,纬度,EPSG\n001,114.31,30.54,4490")
        return inputs


def matched(case: Question, first: Json, last: Json | None) -> bool:
    row = first["entries"][-1]
    if row["user"] != case.text or not row.get("answer"):
        return False
    if not case.expected:
        return not (
            first["current"] or row.get("options") or row.get("retry") or row.get("basisQuestions")
        )
    if case.reply:
        if first["current"] or not first.get("pending") or not last:
            return False
        if case.missing:
            questions = row.get("basisQuestions", [])
            if (
                len(questions) != 1
                or questions[0]["missing"] != list(case.missing)
                or row.get("options")
            ):
                return False
        if case.kind == "csv" and row.get("options") != [case.reply]:
            return False
        if case.kind == "layers" and not row.get("bufferRequest"):
            return False
        if not last["entries"][-1].get("answer") or last["entries"][-1]["user"] != case.reply:
            return False
    state = last if case.reply else first
    if not state or state.get("pending") or not (result := state["current"]) or result["version"] != 1:
        return False
    if not all(result["query"].get(k) == v for k, v in case.expected.items()):
        return False
    for key, turn in case.turns.items():
        source = result["origins"].get(key, {})
        if (
            source.get("turn") != turn
            or source.get("source") != "user"
            or source.get("value") != case.expected[key]
            or not source.get("quote")
            or source["quote"] not in state["entries"][turn - 1]["user"]
        ):
            return False
    return True


def questions(archive: Path) -> Iterator[Question]:
    tabs = {
        name: PromptTable(read_blob(archive, f"test_{name}.py"), digest)
        for name, digest in DIGESTS.items()
    }
    t = tabs["survey_prompt"]
    goal = t.constant("GOAL") + "，"
    name = "test_prompt_does_not_supply_a_preset"
    for i, (phrase, missing) in enumerate(t.cases(name, "phrase, missing"), 1):
        yield Question(
            f"{name}[{i}]",
            "survey",
            goal + phrase + "。",
            "检查点残差，EPSG:4547，椭球高",
            {"epsg": 4547, "datum": "椭球高"},
            missing,
            {"epsg": 2, "datum": 2},
        )
    for name in (
        "test_conflicting_or_embedded_question_requires_manual_edit",
        "test_unsupported_basis_or_malformed_number_cannot_use_preset",
    ):
        for i, phrase in enumerate(t.cases(name, "phrase"), 1):
            yield Question(f"{name}[{i}]", "survey", goal + phrase)
    datum = tabs["survey_epsg"].constant("DATUM")
    basis = {"epsg": 4547, "datum": datum}
    name = "test_epsg_and_datum_are_separate_parameters"
    for i, separator in enumerate(t.cases(name, "separator"), 1):
        yield Question(
            f"{name}[{i}]",
            "survey",
            goal + "EPSG:4547" + separator + datum + "。",
            expected=basis,
            turns={"epsg": 1, "datum": 1},
        )

    t = tabs["survey_epsg"]
    goal = t.constant("GOAL") + "，"
    name = "test_single_broken_code_requires_reentry"
    for i, fragment in enumerate(t.cases(name, "fragment"), 1):
        yield Question(
            f"{name}[{i}]",
            "survey",
            goal + fragment + "；" + datum + "。",
            "EPSG:4547",
            basis,
            ("epsg",),
            {"epsg": 2, "datum": 1},
        )
    name = "test_ambiguous_marker_is_not_rewritten"
    for i, phrase in enumerate(t.cases(name, "phrase"), 1):
        yield Question(f"{name}[{i}]", "survey", goal + phrase)
    name = "test_projection_and_height_year_stay_separate"
    for i, label in enumerate(t.cases(name, "label"), 1):
        yield Question(
            f"{name}[{i}]", "survey", goal + label + datum, expected=basis, turns={"epsg": 1, "datum": 1}
        )

    t = tabs["crs_prompt"]
    name = "test_only_missing_role_is_filled"
    base = {"source": 4490, "epsg": 4547, "radius": 500}
    for i, (role, _, key, code) in enumerate(t.cases(name, "role,expected,missing,code"), 1):
        yield Question(
            f"{name}[{i}]",
            "layers",
            role + "，" + t.constant("GOAL"),
            f"EPSG:{code}",
            base | {"area_unit": "亩"},
            turns={key: 2, "radius": 1},
        )
    name = "test_pair_assignment_preserves_order_and_other_requirements"
    rest = "，用 CSV 点表做半公里缓冲区，按地块统计覆盖面积（km²），导出地块未覆盖面图层。"
    for i, (codes, expected) in enumerate(t.cases(name, "codes,expected"), 1):
        yield Question(
            f"{name}[{i}]",
            "csv",
            codes + rest,
            expected + rest,
            base | {"sites_format": "csv", "export_uncovered": True, "area_unit": "平方公里"},
        )
    name = "test_no_automatic_correction_for_conflict_invalidity_or_alternatives"
    for i, codes in enumerate(t.cases(name, "codes"), 1):
        yield Question(f"{name}[{i}]", "layers", codes + "，学校周边300米缓冲区")


def main(archive: Path) -> int:
    counts: Counter[str] = Counter()
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / "补答.smartapp"
        for case in questions(archive):
            app = Service(Project(path))
            key = app.db.create()
            first = run(app, key, case.text, case.files())
            last = run(Service(Project(path)), key, case.reply) if case.reply else None
            if matched(case, first, last):
                counts["重开补答" if case.reply else "整句" if case.expected else "拒绝"] += 1
            else:
                print(case.name)
                counts["差异"] += 1
    print(dict(counts))
    return int(bool(counts["差异"]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(main(cli.parse_args().archive))
