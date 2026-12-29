"""The Chinese full-grid report and the numerical validity table must describe the same cells."""

import numpy as np
import pytest
from sa_tools.registry import execute
from test_ndvi import scene

from tools import replay_migrated


def test_K18_03_RS_F16_ndvi_partition_test_file_is_pinned():
    suite = replay_migrated.SUITES["test_ndvi_table.py"]
    assert suite.digest == "d946fe6bef9a1dea27d0ec15cdde225eea3eabe0332c55378206cd0caf31ceca"


@pytest.mark.parametrize("size", [1, 17, 1025])
def test_K18_03_RS_F16_full_grid_report_including_partial_tiles(size):
    red = np.tile(np.array([1, -99, 1, -99, 0, 1]), (2, size))
    nir = np.tile(np.array([1, 1, -99, -99, 0, np.nextafter(-1.0, 0.0)]), (2, size))
    data = scene(red=red, nir=nir)
    result = execute("rs.ndvi", {}, [data])
    assert not result.error
    value = result.result
    assert value["pixelReport"] == [
        [name, 2 * size, 16.6667]
        for name in ("有效", "仅红光无效", "仅近红外无效", "两波段均无效", "分母为零", "分母不稳定")
    ]
    for (_, count, percent), detail in zip(value["pixelReport"], value["validity"]["rows"], strict=True):
        assert count == detail["pixels"] and percent == detail["grid_percent"]


@pytest.mark.parametrize("column,value", [(0, "错行"), (1, True), (2, 50.0)])
def test_K18_03_K01_04_report_is_verified_before_packaging(tmp_path, monkeypatch, column, value):
    from sa_agent.work import Service
    from sa_tools.project import Project, ProjectRef
    from test_lineage import run

    app = Service(Project(tmp_path / "影像.smartapp"))
    k = app.db.create()
    current = run(app, k, "计算植被指数", [scene()])["current"]
    ref = ProjectRef(app.db.path, k)
    before = execute("rs.ndvi_archive", {"version": 1}, [], workspace=ref)
    assert not before.error
    original = ProjectRef.checked_version
    old = False

    def changed(self, n):
        version, record, files = original(self, n)
        if old:
            record.pop("pixelReport")
        else:
            record["pixelReport"][0][column] = value
        return version, record, files

    monkeypatch.setattr(ProjectRef, "checked_version", changed)
    assert (
        execute("rs.ndvi_archive", {"version": current["version"]}, [], workspace=ref).error
        == "integrity"
    )
    old = True
    old_package = execute("rs.ndvi_archive", {"version": 1}, [], workspace=ref)
    assert old_package.result["sha256"] == before.result["sha256"]
