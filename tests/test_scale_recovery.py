"""Keep proven classifications when an inclusive decimal boundary is ambiguous."""

from hashlib import sha256

from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_scale_threshold import scaled_pair

SAY = "比较两期影像，第 1 波段，阈值 0.9"


def test_RS_D04_K18_03_K07_03_K11_04_preserve_map_after_scale_conflict(tmp_path):
    path = tmp_path / "换算比例.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    conflict = scaled_pair(3, "0.3")
    safe = scaled_pair(4, "0.3")
    empty = run(app, key, SAY, conflict)
    assert not empty["current"] and not empty["pending"]
    row = empty["entries"][-1]
    assert all(word in row["answer"] for word in ("第 2 行", "第 2 列", "比例", "阈值"))
    assert "version" not in row and "retainedVersion" not in row
    first = run(app, key, SAY, safe)["current"]
    assert first["version"] == 1 and first["stats"]["area"] == 100
    assert first["stats"]["increase"] == 1
    data = app.db.raster(key, 1, archive=True)
    assert sha256(data).hexdigest() == first["rasterId"]
    rejected = run(app, key, SAY, conflict[::-1])
    assert rejected["current"] == first and not rejected["pending"]
    row = rejected["entries"][-1]
    assert row["retainedVersion"] == 1 and "version" not in row
    assert "仍保留第 1 版" in row["answer"] and "100 平方米" not in row["answer"]
    app = Service(Project(path))
    assert app.db.raster(key, 1, archive=True) == data
    second = run(app, key, "阈值改成 2")["current"]
    assert second["version"] == 2 and second["stats"]["area"] == 0
    assert run(app, key, "撤回")["current"] == first
    assert run(app, key, "重做")["current"] == second
