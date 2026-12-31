"""Correct an old distance in two different branches and verify the original map."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_cli import invoke
from test_lineage import run
from test_radius_history import earlier_distance
from test_radius_precision import BELOW


@pytest.mark.parametrize("buffer", [False, True])
def test_K01_04_K01_05_K07_20_distances_across_branches_and_cli(tmp_path, buffer):
    path = tmp_path / "复查距离.smartapp"
    app, key = earlier_distance(path, value="499.99999999999998米", buffer=buffer)
    first = app.db.read(key)["current"]
    change = "半径改为" if buffer else "改为"
    next_value = "25.50001" if buffer else BELOW
    changed = run(app, key, change + next_value + "米")["current"]
    assert changed["version"] == 2 and changed["query"]["radius"] == float(next_value)
    assert run(app, key, "撤销")["current"] == first
    confirmed = run(app, key, change + "500米")["current"]
    assert confirmed["version"] == 3 and confirmed["query"] == first["query"]
    assert confirmed["origins"]["radius"]["quote"] == "500米"
    assert confirmed["origins"]["radius"]["turn"] == 4
    reopened = Service(Project(path))
    ref = ProjectRef(reopened.db.path, key)
    review = execute("project.audit", {}, [], workspace=ref)
    assert not review.error and review.result["radiusReview"] == [1]
    assert review.result["versions"] == 3
    code, report = invoke("project.audit", "--params", "{}", "--project", str(path), "--chat", key)
    assert not code and report["results"][0]["result"] == review.result
    for version, record in enumerate((first, changed, confirmed), 1):
        assert reopened.db.read(key, version)["current"] == record
    reply = run(reopened, key, "核对本次对话")
    assert len(reply["entries"][-1]["problems"]) == 1
    assert reply["current"] == confirmed
    assert run(reopened, key, "撤销")["current"] == first
    assert run(reopened, key, "重做")["current"] == confirmed
