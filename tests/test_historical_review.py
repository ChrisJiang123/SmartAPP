"""Stored files and their digests are coherent. The original tags still need review."""

from contextlib import closing

from sa_agent.work import Service
from sa_tools.project import ChatPosition, Project
from sa_tools.registry import execute
from test_change import Q
from test_lineage import run
from test_project_audit import check
from test_project_commit import snapshot
from test_raster_nodata import raster
from test_raster_replacement import PROMPT, replacements


def earlier(path):
    app = Service(Project(path))
    key = app.db.create()
    _, dupe, good = replacements()
    # In the earlier reader, a nonrepresentable missing value fell back to 0.
    # The first of two pixel sizes was used. Reproduce those inputs alongside
    # their old interpretation without disabling current tag checks.
    before = raster("256", name="隐私名称.tif")
    reply = execute("rs.change", Q, [raster("0", name=before.name), good])
    original = reply.result | {"notices": reply.notices, "losses": reply.losses, "demo": False}
    assert original["stats"]["valid"] == 3 and original["stats"]["area"] == 0
    app.db.save(
        key,
        {"user": PROMPT, "answer": "此前版本"},
        expected=ChatPosition(0, 0, None),
        files=[before, dupe],
        output=original,
        command="rs.change",
    )
    return app, key


def test_K01_04_K01_05_K18_03_review_discloses_the_affected_version_and_no_payload(tmp_path):
    path = tmp_path / "归档.smartapp"
    app, key = earlier(path)
    before = snapshot(app.db)
    result = check(app, key)
    assert not result.error and result.result["rasters"] == 1
    assert result.result["rasterReview"] == [
        {"version": 1, "source": "before", "reason": "nodata"},
        {"version": 1, "source": "after", "reason": "grid"},
    ]
    assert "隐私名称" not in str(result) and ".tif" not in str(result)
    assert snapshot(app.db) == before
    with closing(app.db.connect()) as db, db:
        db.execute("UPDATE rasters SET content=x'01'")
    assert check(app, key).error == "integrity"


def test_K01_05_K18_03_inspect_detached_versions_without_changing_valid_current(tmp_path):
    app, key = earlier(tmp_path / "分支.smartapp")
    run(app, key, "撤销")
    current = run(app, key, PROMPT, [raster(), replacements()[-1]])["current"]
    assert current["version"] == 2 and current["stats"]["area"] == 100
    review = check(app, key).result
    assert review["versions"] == 2 and [r["version"] for r in review["rasterReview"]] == [1, 1]
    assert app.state(key)["current"] == current
