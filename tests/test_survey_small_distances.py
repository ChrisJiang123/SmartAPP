"""A point off the hull must not be displayed at a distance of zero metres."""

import re

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_lineage import run
from test_survey import Q
from test_survey_distribution import synthetic


@pytest.mark.parametrize("distance", [1e-7, 1e-6, 4e-4, 0.125, 100])
def test_K18_03_K07_03_nonzero_hull_distance_in_messages_and_reopen(tmp_path, distance):
    file = synthetic(checks=[(10, 20), (30, 60), (100 + distance, 40)])
    report = execute("survey.fit", Q, [file])
    stats = report.result["stats"]
    actual = stats["maxOutside"]
    assert actual > 0 and stats["outside"] == 1
    root = tmp_path / "核对.smartapp"
    app = Service(Project(root))
    key = app.db.create()
    state = run(app, key, "求四参数，EPSG:4547，椭球高", [file])
    answer = state["entries"][-1]["answer"]
    for message in [answer, report.notices[-1]]:
        match = re.search(r"最大外推距离 (\S+) 米", message)
        assert match and float(match[1]) == pytest.approx(actual)
        if distance == 100:
            assert match[1] == "100.000"
    replay = Service(Project(root)).state(key)
    assert replay["current"]["rows"][-1]["outsideM"] == actual
    assert replay["entries"][-1]["answer"] == answer
