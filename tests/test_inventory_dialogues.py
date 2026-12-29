"""A command can cover multiple modules. Require a full dialogue for each exercised path."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_command_equivalence import HISTORY, INPUTS
from test_csv_points import table
from test_declared_buffer import school
from test_lineage import run
from test_site_columns import SELECTION, sites

from tools.check_inventory_calls import Observation, routes, tracing

# The examples, test suites and benchmark are assets, not user operations. The registry
# description route is checked separately by the command metadata tests.
AUXILIARY = {"tests/", "examples/", "bench/", "smartgis/plan_templates.py"}
SPECIAL = {
    "smartgis/csv_reading.py": "csv",
    "smartgis/site_columns.py": "columns",
    "core/sg_agent/revision.py": "revision",
}


def groups():
    by_route = {}
    for claim in routes():
        if claim.original not in AUXILIARY:
            key = (claim.command, SPECIAL.get(claim.original, "base"))
            by_route.setdefault(key, []).append(claim)
    return by_route


def setup(app, key, command, scope):
    if scope == "columns":
        return [sites(**SELECTION), school()[1]], [
            "学校周边800米缓冲区",
            "统计学校八百米覆盖面积",
            "查学校0.8公里缓冲",
        ]
    if scope == "csv":
        return [table("北坐标,点号,东坐标,EPSG\n3300000,001,500000,4547")], INPUTS[command][1]
    if scope == "revision" or command in HISTORY:
        if scope == "revision":
            prerequisite, words = "gis.buffer", ["半径改为900米", "调整到九百米", "把半径改成0.9公里"]
        else:
            prerequisite, words = HISTORY[command]
        make, prior = INPUTS[prerequisite]
        assert run(app, key, prior[0], make())["current"]["version"] == 1
        return [], words
    make, words = INPUTS[command]
    return make(), words


def test_K18_02_every_implementation_has_an_assigned_scenario():
    rows = routes()
    assert {r.original for r in rows if r.original in AUXILIARY} == AUXILIARY
    active = [r for items in groups().values() for r in items]
    assert len(active) == 43 and all(r.module.startswith("core/") for r in active)
    assert set(SPECIAL) <= {r.original for r in active}


@pytest.mark.parametrize("command,scope", groups())
def test_K18_02_K18_03_three_utterances_each_visit_the_implementation(tmp_path, command, scope):
    claims = groups()[command, scope]
    app = Service(Project(tmp_path / "清单.smartapp"))
    seen = set()
    for i in range(3):
        key = app.db.create()
        files, forms = setup(app, key, command, scope)
        words = forms[i]
        seen.add(words)
        # Exclude all fixture creation and any preceding turn, including the prerequisite.
        probe = Observation(claims)
        with tracing(probe):
            probe.active = True
            try:
                state = run(app, key, words, files)
            finally:
                probe.active = False
        assert command in probe.commands
        for claim in claims:
            assert claim.module in probe.modules, (claim.original, claim.module, words)
        assert state["entries"][-1]["user"] == words and state["entries"][-1]["answer"]
        if scope == "revision":
            assert state["current"]["version"] == 2 and state["current"]["query"]["radius"] == 900
    assert len(seen) == 3
