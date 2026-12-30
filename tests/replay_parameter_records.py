"""Compare archived parameter source records with the current project lineage."""

import argparse
import ast
import hashlib
from collections.abc import Callable
from pathlib import Path

from replay_change import run as run_tests
from replay_professional import select
from sa_agent.work import Service
from sa_spec.models import Json
from sa_tools.project import Project
from test_declared_buffer import school
from test_delegated_buffer import GOAL
from test_lineage import run as say
from test_survey import sample

HASHES = {
    "core/sg_spec/parameter_sources.py": "758302362e3884bdcfac4e7e9a2fd1004d6e796da5d2be4298485c7fa264798f",
    "smartgis/parameter_sources.py": "2f9df775d49237a28463d6c58439dac18bef6d66f98f06da2c469f00ad4036e3",
    "tests/test_source_records.py": "87882e2ec6d0cb952403c4f0a67920aaa1e1276326bd747aa5847f7cb01a0c0e",
}


def value_match(original: Json, item: Json) -> None:
    assert item["value"] == original["value"] and type(item["value"]) is type(original["value"])


def radius_match(original: Json, item: Json, words: str) -> None:
    value_match(original, item)
    if original["source"] == "按要求采用预设":
        assert item["source"] == "default"
        assert item["delegation"] == {"turn": 1, "quote": words}
        assert "quote" not in item and "turn" not in item
    else:
        assert original["source"] == "需求提取" and item["source"] == "user"
        assert item["quote"] == words and item["turn"] == 1 and "delegation" not in item


def replay_radius(root: Path, previous: Callable[..., Json], phrase: str, delegated: str) -> None:
    path = root / "来源.smartapp"
    service = Service(Project(path))
    key = service.db.create()
    words = phrase or delegated
    query = GOAL + ("，" + words if words else "")
    initial = say(service, key, query, school())
    reference = previous(300.0, phrase=phrase, delegated=delegated)
    if not words:
        # SmartApp leaves this unresolved unless the user states or delegates a distance.
        assert reference["source"] == "模板预设" and reference["value"] == 300.0
        assert initial["current"] is None and initial["pending"]
        return
    first = initial["current"]["origins"]["radius"]
    radius_match(reference, first, words)
    reopened = Service(Project(path))
    changed = say(reopened, key, "改成12.5米")["current"]["origins"]["radius"]
    adjusted = previous(12.5, phrase=phrase, delegated=delegated)
    value_match(adjusted, changed)
    assert adjusted["source"] == "参数调整" and words in adjusted["reason"]
    assert changed["quote"] == "12.5米" and changed["turn"] == 2
    lineage = say(reopened, key, "查看来源")["entries"][-1]["lineage"]
    assert [v["origins"]["radius"] for v in lineage] == [first, changed]


def replay_grid(root: Path, previous: Callable[..., Json], shared: bool) -> None:
    service = Service(Project(root / "来源.smartapp"))
    key = service.db.create()
    text = "EPSG:4547" if shared else "源 EPSG:4547，计算投影 EPSG:4547"
    state = say(service, key, text + "，学校周边300米缓冲区", school())
    current = state["current"]["origins"]
    values = {"source": 4547, "epsg": 4547}
    fields = {key: {"label": key, "default": 4547} for key in values}
    archived = previous(fields, values, values, shared_epsg=shared, required_source=False)
    for name in values:
        value_match(archived[name], current[name])
        assert (archived[name]["source"] == "共用投影约定") is shared
        assert current[name]["source"] == "user"
    assert current["shared_crs"]["value"] is shared
    assert (current["source"]["quote"] == current["epsg"]["quote"]) is shared


def replay_datum(root: Path, previous: Callable[..., Json]) -> None:
    service = Service(Project(root / "来源.smartapp"))
    key = service.db.create()
    state = say(service, key, "求四参数，EPSG:4547，椭球高", [sample()])
    values = {"epsg": 4547, "datum": "椭球高"}
    archived = previous(
        {key: {"label": key, "default": value} for key, value in values.items()},
        values,
        values,
        shared_epsg=False,
        required_source=False,
    )
    for name in values:
        claim = state["current"]["origins"][name]
        value_match(archived[name], claim)
        assert claim["source"] == "user" and archived[name]["source"] == "需求提取"


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    schema = sources["core/sg_spec/parameter_sources.py"]
    logic = sources["smartgis/parameter_sources.py"]
    contract = sources["tests/test_source_records.py"]
    (case,) = [
        node
        for node in ast.parse(contract).body
        if isinstance(node, ast.ClassDef) and node.name == "SourceRecords"
    ]
    keep = {
        "test_replay_keeps_distinct_reasons_for_identical_values",
        "test_adjustments_preserve_the_original_basis",
        "test_untrusted_source_is_not_a_validated_record",
    }
    case.body = [node for node in case.body if isinstance(node, ast.FunctionDef) and node.name in keep]
    if len(case.body) != len(keep):
        raise ValueError("归档用例不完整")
    return "\n\n".join(
        [
            schema,
            """import sys
import pytest
import unittest
from collections.abc import Iterator, Mapping
from typing import assert_type
from pydantic import ValidationError
from replay_parameter_records import replay_radius, replay_grid, replay_datum
ps=sys.modules[__name__]""",
            *select(logic, ("DEFAULT_CHECKS", "display", "plan_sources", "report_lines")),
            *select(contract, ("radius",)),
            ast.unparse(case),
            """
@pytest.mark.parametrize("phrase,delegated",[("",""),("0.3公里",""),("三百米",""),("","半径你定")])
def test_radius(tmp_path,phrase,delegated):
    replay_radius(tmp_path,radius,phrase,delegated)


@pytest.mark.parametrize("shared",[True,False])
def test_projected_roles(tmp_path,shared):
    replay_grid(tmp_path,plan_sources,shared)


def test_datum(tmp_path):
    replay_datum(tmp_path,plan_sources)
""",
        ]
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run_tests(cli.parse_args().archive, prepare))
