"""Use the parameters of the version being viewed, including on a non-linear history."""

from sa_agent.work import Service
from sa_tools.project import Project
from test_integer_audit import prior
from test_lineage import run
from test_raster_preview_grid import pixels


def test_K09_09_K11_04_before_and_after_kept_per_version_across_branches(tmp_path):
    path = tmp_path / "比较参数.smartapp"
    app, key = prior(path)
    first = app.state(key)["current"]
    second = run(app, key, "比较两期影像，第 2 波段，阈值 5")["current"]
    third = run(app, key, "阈值改成 9")["current"]
    assert third["stats"]["changed"] == 0 and second["stats"]["changed"] == 1
    assert run(app, key, "撤销")["current"] == second
    newer = run(app, key, "阈值改成 6")
    assert newer["before"] == second and newer["current"]["version"] == 4
    reopened = Service(Project(path))
    current = reopened.state(key)
    assert current["before"]["query"]["threshold"] == 5
    assert current["current"]["query"]["threshold"] == 6
    original_view = run(reopened, key, "撤销")
    assert original_view["before"] == first
    assert original_view["before"]["query"]["band"] == 1
    assert original_view["current"]["query"]["band"] == 2
    assert (pixels(first["preview"])[0, 0] != pixels(second["preview"])[0, 0]).any()
