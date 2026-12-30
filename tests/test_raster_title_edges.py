"""Changing the caption for a corner-only revision keeps its full-size preview."""

from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_raster_edges import corner_pair

CAPTION = "沿江试验范围北区两期影像变化示例成果与四角像元对照记录"


def test_K09_09_K11_04_before_and_after_titles_remain_distinct_when_the_caption_wraps(tmp_path):
    app = Service(Project(tmp_path / "影像对比.smartapp"))
    key = app.db.create()
    files = corner_pair()[2]
    old = run(app, key, "比较两期影像，第 1 波段，阈值 10", files)["current"]
    both = run(app, key, "标题改成" + CAPTION)
    current, before = both["current"], both["before"]
    assert current["query"]["title"] == CAPTION and before["query"]["title"] == old["query"]["title"]
    assert current["version"] == 2 and before["version"] == 1
    assert current["preview"] == before["preview"] == old["preview"]
    assert current["extent"] == before["extent"] and current["stats"]["changed"] == 4
    assert run(app, key, "撤销")["current"] == old
    assert run(app, key, "重做")["current"] == current
