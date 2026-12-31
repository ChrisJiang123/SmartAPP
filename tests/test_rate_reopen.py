"""Rounded table endpoints and exact historical coverage survive a copied project."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_archive_area_loss import boundary, export, saved, strip
from test_lineage import run


def test_K01_04_K07_06_K11_03_K18_03_review_a_partial_rate_after_export(tmp_path):
    source = tmp_path / "窄条覆盖.smartapp"
    app, key, first = saved(source, boundary(strip(9 + 1 / 262144, 1, 256)))
    original, rows = export(app, key)
    assert rows[0]["percent"] == "100.0" and first["remaining"] == 1 / 1024
    packed = run(app, key, "导出地块覆盖包")["entries"][-1]
    assert "仍有部分未覆盖" in packed["answer"]
    initial = run(app, key, "地块0的覆盖率是多少")["entries"][-1]
    old_rate = initial["parcelLookup"]
    assert old_rate["coveragePercent"] == 100 - 100 / 262144 and "99.9996%" in initial["answer"]
    changed = run(app, key, "改成20米")["current"]
    folder = shutil.copytree(source, tmp_path / "覆盖率副本.smartapp")
    other = Service(Project(folder))
    before = run(other, key, "第1版的地块0的覆盖比例是多少")
    assert before["current"] == changed and before["entries"][-1]["parcelLookup"] == old_rate
    assert before["entries"][-1]["answer"] == initial["answer"]
    now = run(other, key, "地块0被覆盖了百分之多少")
    assert now["current"] == changed and now["entries"][-1]["parcelLookup"]["coveragePercent"] == 100
    assert "覆盖率为 100%" in now["entries"][-1]["answer"]
    assert run(other, key, "撤销")["current"] == first
    assert export(other, key)[0].result["sha256"] == original.result["sha256"]
    assert run(other, key, "地块0的覆盖率")["entries"][-1]["parcelLookup"] == old_rate
    assert run(other, key, "重做")["current"] == changed
    review = run(Service(Project(folder)), key, "核对本次对话")
    assert review["current"] == changed and review["entries"][-1]["audit"]["archiveReferences"] == 1
    assert len(app.db.read(key)["entries"]) == 4
