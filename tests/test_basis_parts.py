"""A missing field has a stable identity even when the words appear in reverse order."""

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_lineage import run
from test_survey import sample

from tools import replay_migrated


@pytest.mark.parametrize(
    "phrase,parts",
    [
        (
            "测绘精度检查；高程基准待核对，投影未核实。",
            ["测绘精度检查", "；", {"fields": ["datum"]}, "，", {"fields": ["epsg"]}, "。", ""],
        ),
        (
            "求四参数，投影和高程基准都不知道。",
            ["求四参数", "，", {"fields": ["epsg", "datum"]}, "。", ""],
        ),
        (
            "求四参数。ＥＰＳＧ 编号：待核实；高程系统 未提供",
            ["求四参数", "。", {"fields": ["epsg"]}, "；", {"fields": ["datum"]}],
        ),
    ],
)
def test_K18_03_K07_03_preserve_unconfirmed_field_order_across_reopen(tmp_path, phrase, parts):
    root = tmp_path / "基准.smartapp"
    app = Service(Project(root))
    key = app.db.create()
    doc = sample().model_copy(update={"source_epsg": 4547, "height_datum": "椭球高"})
    first = run(app, key, phrase, [doc])
    missing = first["entries"][-1]["basisQuestions"]
    assert missing == [{"parts": parts, "missing": ["epsg", "datum"]}]
    assert first["pending"] and not first["current"]
    app = Service(Project(root))
    second = run(app, key, "EPSG:4547")
    assert second["entries"][0]["basisQuestions"] == missing
    assert second["entries"][-1]["choiceKind"] == "height_datum"
    done = run(app, key, "椭球高")["current"]
    assert done["origins"]["epsg"]["turn"] == 2
    assert done["origins"]["datum"]["turn"] == 3


@pytest.mark.parametrize(
    "words",
    ["EPSG:45 47", "EPSG:4547 → 4548", "4548 转为 EPSG:4547", "EPSG:4547，8", "参考坐标系为地方坐标系"],
)
def test_K18_03_K02_02_do_not_complete_a_competing_projected_code(words):
    from sa_agent.survey_basis import projection

    with pytest.raises(Issue):
        projection(words)


def test_K18_03_K02_02_pinned_basis_source():
    assert (
        replay_migrated.SUITES["test_survey_basis.py"].digest
        == "1240f051fb8209a768a86125445bd22437938a7d4ebebcdf136bd4ab9e385c98"
    )
