"""Synthetic pairs exercising the importer. The external archive stays local."""

import json

import pytest
from replay_coordinates import Case, materialize, rehearse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project


def row(n):
    return {
        "id": f"fixture-{n}",
        "group": "假东移",
        "reference": "合成回归测试",
        "input": "point" if n % 2 else "csv",
        "source": 4547,
        "target": 4547,
        "valid": {"E": 500002 + n, "N": 3320000 + n},
        "invalid": {"E": 38500002 + n, "N": 3320000 + n},
        "must_mention": ["计算投影适用区域"],
    }


def save(path, records):
    path.write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records), encoding="utf-8"
    )


def test_K01_08_K02_02_replay_and_reopen(tmp_path):
    cases = tmp_path / "外部坐标.jsonl"
    save(cases, [row(i) for i in range(12)])
    data = cases.read_bytes()
    destination = tmp_path / "独立回归.smartapp"
    result = rehearse(cases, destination)
    assert result["accepted"] == result["blocked"] == result["matched"] == 12
    assert cases.read_bytes() == data
    repo = Project(destination)
    app = Service(repo)
    assert len(result["chats"]) == 12 and len(set(result["chats"])) == 12
    for n, k in enumerate(result["chats"]):
        state = app.state(k)
        assert state["current"]["version"] == 1 and state["current"]["crs"] == 4547
        assert repo.lineage(k, 1)[0]["command"] == "crs.project"
        assert state["entries"][-1]["audit"]["versions"] == 1
    with pytest.raises(FileExistsError):
        rehearse(cases, destination)


@pytest.mark.parametrize("kind", ["few", "duplicate", "wrong", "repeat", "nonfinite", "missing", "bool"])
def test_K01_08_no_partial_directory(tmp_path, kind):
    rows = [row(i) for i in range(12)]
    if kind == "few":
        rows.pop()
    if kind == "duplicate":
        rows[-1]["id"] = rows[0]["id"]
    if kind == "wrong":
        rows[1]["must_mention"] = ["显然不匹配的诊断"]
    if kind == "repeat":
        rows[0]["invalid"] = rows[0]["valid"]
    if kind == "nonfinite":
        rows[0]["valid"]["E"] = float("inf")
    if kind == "missing":
        rows[0]["must_mention"] = []
    if kind == "bool":
        rows[0]["valid"]["N"] = False
    cases = tmp_path / "测试.jsonl"
    save(cases, rows)
    destination = tmp_path / "未完成.smartapp"
    with pytest.raises((ValueError, Issue)):
        rehearse(cases, destination)
    assert list(tmp_path.iterdir()) == [cases]


@pytest.mark.parametrize(
    ("kind", "name"),
    [("survey_source", "survey.fit"), ("survey_reference", "survey.fit"), ("parcels", "gis.near")],
)
def test_K01_08_fill_only_specified_coordinates(kind, name):
    data = row(0) | {"input": kind}
    case = Case.model_validate(data)
    command, _, valid = materialize(case, case.valid)
    _, _, invalid = materialize(case, case.invalid)
    assert name == command
    assert len(valid) == len(invalid) and valid[0] != invalid[0] and valid[1:] == invalid[1:]
