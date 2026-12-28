"""Describe each version using its own settings, including siblings of a revision."""

from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_lineage import run
from test_project_audit import branch
from test_uncovered import dataset


def test_K01_05_branch_summary_matches_version_order(tmp_path):
    _, svc, k = branch(tmp_path)
    ref = ProjectRef(svc.db.path, k)
    items = execute("project.lineage", {"branches": True}, [], workspace=ref).result["branchParams"]
    assert len(items) == 4
    assert items[0] == items[1] and items[0]["red_band"] == 2 and items[0]["nir_band"] == 1
    assert items[2]["crs"] == 4547 and items[2]["meridian"] == 114
    assert items[3]["band"] == 1 and items[3]["threshold"] == 5 and items[3]["crs"] == 4547
    assert all(
        set(x).isdisjoint(
            ["rows", "stats", "origins", "title", "preview", "dataset", "files", "archive"]
        )
        for x in items
    )
    state = run(svc, k, "查看版本关系")
    assert state["entries"][-1]["branchParams"] == items
    assert state["current"]["version"] == 3


def test_K01_05_buffer_settings_own_branch_no_cross_chat(tmp_path):
    svc = Service(Project(tmp_path / "相同标题.smartapp"))
    k = svc.db.create()
    run(svc, k, "半径10米缓冲区", dataset())
    run(svc, k, "改成50米")
    run(svc, k, "撤销")
    run(svc, k, "改成100米")
    run(svc, k, "导出覆盖面")
    other = svc.db.create()
    run(svc, other, "半径500米缓冲区", dataset())
    msg = run(svc, k, "查看版本树")["entries"][-1]
    assert [x["radius"] for x in msg["branchParams"]] == [10, 50, 100, 100]
    assert msg["branchParams"][3]["export_coverage"]
    assert not msg["branchParams"][2].get("export_coverage")
