"""Every independent, located diagnosis remains visible in the same layer report."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import layer
from test_lineage import run


def multi_error():
    def ring(x):
        return [[[x, 30], [x + 0.02, 30], [x + 0.02, 30.02], [x, 30.02], [x, 30]]]

    file = layer("用地", "Polygon", [ring(114), ring(114.01)], 4490)
    raw = json.loads(file.content)
    for feature in raw["features"]:
        feature["id"] = "private-value"
    file.content = json.dumps(raw)
    return file


@pytest.mark.parametrize(
    ("query", "code", "notice"),
    [
        ({"source": 4490, "epsg": 4548}, "crs", "计算投影 EPSG:4548"),
        ({"source": 4326}, "source_conflict", "指定的源 EPSG:4326"),
    ],
)
def test_K02_02_K01_03_combined_number_boundary_and_crs_problems(query, code, notice):
    data = multi_error()
    before = data.model_dump()
    result = execute("data.check", query, [data])
    assert result.outcome == "unchanged" and data.model_dump() == before
    assert set(result.result["issues"]) == {"duplicate", "overlap", code}
    info = result.result["layers"][0]
    assert info["identifierConflict"] == {"order": "features", "position": 1, "related_position": 2}
    assert info["crs"] == 4490 and "calculationBounds" not in info
    for detail in ("第 2 个要素的编号相同", "第 2 个要素的内部重叠", notice):
        assert info["detail"].count(detail) == 1
        assert "".join(result.notices).count(detail) == 1
    assert "private-value" not in str(result.model_dump())


def test_K02_02_K18_03_fixing_one_issue_does_not_clear_other_findings(tmp_path):
    path = tmp_path / "同时检查.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    first = run(app, key, "预检图层，源 EPSG:4490，计算投影 EPSG:4548", [multi_error()])
    assert first["pending"] and not first["current"]
    problems = first["entries"][-1]["problems"]
    assert len(problems) == 1 and all(s in problems[0] for s in ("编号相同", "内部重叠", "4548"))
    updated = run(Service(Project(path)), key, "改用计算投影 EPSG:4547")
    assert updated["pending"] == first["pending"] and not updated["current"]
    assert updated["entries"][0]["problems"] == problems
    row = updated["entries"][-1]["inspection"][0]
    assert row["issues"] == ["duplicate", "overlap"] and row["calculationCrs"] == 4547
    assert "4548" not in row["detail"] and "编号相同" in row["detail"] and "内部重叠" in row["detail"]
