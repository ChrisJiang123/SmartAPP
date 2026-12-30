"""Reopen an empty chat after the first change was rejected, then retry."""

from sa_agent.work import Service
from sa_tools.project import Project
from test_difference_positions import SAY
from test_integer_difference import scene
from test_lineage import run


def test_RS_D04_K11_04_K18_03_empty_chat_has_no_map_until_computable_pair_arrives(tmp_path):
    path = tmp_path / "修正资料.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    bad = scene(1, 2**56)
    originals = [source.content for source in bad]
    failed = run(app, key, SAY, bad)
    assert not failed["current"] and not failed["before"] and not failed["pending"]
    last = failed["entries"][-1]
    assert "retainedVersion" not in last and "version" not in last
    assert "第 1 行" in last["answer"] and "第 1 列" in last["answer"]
    assert [source.content for source in bad] == originals
    app = Service(Project(path))
    assert app.state(key)["current"] is None
    done = run(app, key, SAY, scene(0, 2**56))
    assert done["current"]["version"] == 1 and done["current"]["stats"]["area"] == 100
    report = run(app, key, "核对本次对话")["entries"][-1]
    assert report["audit"]["versions"] == report["audit"]["batches"] == 1
    assert not report.get("problems")
