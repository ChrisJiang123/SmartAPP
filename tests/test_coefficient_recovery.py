"""A rejected calibration cannot replace a result or advance its version."""

from sa_agent.work import Service
from sa_tools.project import Project
from test_difference_positions import SAY
from test_lineage import run
from test_pair_coefficients import image, misaligned
from test_raster_nodata import raster


def corrected():
    return [image("前期.tif", "1.0", "-0"), raster(name="后期.tif", values=((1, 10), (32, 11)))]


def tiny():
    return [image("前期.tif"), image("后期.tif", offset="1e-4000")]


def test_K18_03_K09_09_reject_reopen_correct_and_edit(tmp_path):
    path = tmp_path / "影像标定.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    empty = run(app, key, SAY, misaligned())
    assert not empty["current"] and not empty["pending"]
    last = empty["entries"][-1]
    assert "retainedVersion" not in last and "version" not in last
    assert all(s in last["answer"] for s in ("第 1 层", "偏移", "舍入", "重新"))
    first = run(app, key, SAY, corrected())["current"]
    assert first["version"] == 1 and first["stats"]["area"] == 100
    data = app.db.raster(key, 1, archive=True)
    for pair, reason in [(misaligned(), "舍入"), (tiny(), "零")]:
        state = run(app, key, SAY, pair)
        last = state["entries"][-1]
        assert not state["pending"] and state["current"] == first and "version" not in last
        assert last["retainedVersion"] == 1
        assert all(s in last["answer"] for s in (reason, "偏移", "第 1 层", "仍保留第 1 版"))
        assert "100 平方米" not in last["answer"]
        assert app.db.raster(key, 1, archive=True) == data
    app = Service(Project(path))
    assert app.state(key)["current"] == first
    second = run(app, key, SAY, corrected()[::-1])["current"]
    assert second["version"] == 2 and second["stats"]["decrease"] == 1
    third = run(app, key, "阈值改成 2")["current"]
    assert third["version"] == 3 and third["stats"]["changed"] == 0
    assert run(app, key, "撤回")["current"] == second
    assert run(app, key, "重做")["current"] == third
    assert app.db.raster(key, 1, archive=True) == data
