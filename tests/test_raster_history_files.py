"""Review is read-only. The stored bytes cannot certify the meaning of an old label."""

import hashlib
from unittest.mock import patch

from sa_agent.work import Service
from sa_tools import audit
from sa_tools.project import Project
from test_historical_review import earlier
from test_lineage import run
from test_project_audit import check
from test_raster_nodata import raster
from test_raster_replacement import PROMPT, replacements


def test_K01_05_K18_03_RS_D04_archived_download_stays_identical_to_its_receipt(tmp_path):
    path = tmp_path / "复核原件.smartapp"
    app, key = earlier(path)
    old = app.state(key)["current"]
    data = app.db.raster(key, 1, archive=True)
    assert hashlib.sha256(data).hexdigest() == old["rasterId"]
    assert old["stats"]["area"] == 0
    corrected = run(app, key, PROMPT, [raster(), replacements()[-1]])["current"]
    assert corrected["stats"]["area"] == 100
    app = Service(Project(path))
    reviewed = run(app, key, "核对本次对话")
    assert reviewed["current"] == corrected
    assert len(reviewed["entries"][-1]["problems"]) == 2
    assert app.db.raster(key, 1, archive=True) == data
    assert hashlib.sha256(app.db.raster(key, 2, archive=True)).hexdigest() == corrected["rasterId"]


def test_K18_03_K01_05_reuse_header_findings_only_inside_one_explicit_review(tmp_path):
    app, key = earlier(tmp_path / "核对次数.smartapp")
    renamed = run(app, key, "标题改成历史面积")
    assert renamed["current"]["version"] == 2
    with patch.object(audit, "review_headers", wraps=audit.review_headers) as read:
        for i in (1, 2):
            app.state(key)
            assert read.call_count == i - 1
            report = check(app, key)
            assert not report.error
            assert [r["version"] for r in report.result["rasterReview"]] == [1, 1, 2, 2]
            assert read.call_count == i
