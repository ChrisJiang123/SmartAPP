"""Read both TIFFs from the saved archive and trace calibration to each physical band."""

import base64
import io
import math
from zipfile import ZipFile

import numpy as np
import pytest
import tifffile as tif
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change_direction import grids, neighbors, scene
from test_lineage import run
from test_pair_band_records import period
from test_raster_review import tags
from test_zonal import parcels


@pytest.mark.parametrize("zone", [True, False])
@pytest.mark.parametrize("reverse", [True, False])
def test_K18_03_K07_03_sources_follow_roles_in_both_grids(zone, reverse):
    files = [period(1, skip=["scale"]), period(2, skip=["offset"])]
    if reverse:
        files.reverse()
    before = execute("rs.check_pair", {"band": 1}, files).result["bandMetadata"]
    params = {"band": 1, "threshold": 1}
    if zone:
        files.insert(1, parcels([(0, -20, 40, 0)]))
        params["source"] = 4547
    report = execute("rs.zonal" if zone else "rs.change", params, files)
    assert report.result["bandMetadata"] == before
    assert not report.error and "private" not in str(report.notices)
    with ZipFile(io.BytesIO(base64.b64decode(report.result["archive"]))) as bundle:
        for name in ("difference.tif", "change.tif"):
            info = tags(bundle.read(name))
            assert info["threshold"] == "1" and info["band"] == "1"
            assert float(info["common_offset"]) == 0 and float(info["common_scale"]) == 1
            assert "private" not in str(info)
            for side in ("before", "after"):
                assert info[side + "_scale_source"] == before[side]["scaleSource"]
                assert info[side + "_offset_source"] == before[side]["offsetSource"]


@pytest.mark.parametrize("limit", [1e-6, math.nextafter(1.0, 0), 1, math.nextafter(1, math.inf), 1e10])
def test_K18_03_threshold_round_trips_without_applying_calibration_twice(limit):
    files, _ = neighbors(-0.5)
    result = execute("rs.change", {"band": 2, "threshold": limit}, files).result
    with ZipFile(io.BytesIO(base64.b64decode(result["archive"]))) as bundle:
        for name in ("difference.tif", "change.tif"):
            raw = bundle.read(name)
            info = tags(raw)
            assert float(info["threshold"]) == limit and float(info["common_offset"]) == 12
            assert float(info["common_scale"]) == -0.5 and info["band"] == "2"
            assert "SCALE" not in info and "OFFSET" not in info
            with tif.TiffFile(io.BytesIO(raw)) as f:
                page = f.pages[0]
                assert page.nodata == 255 if name == "change.tif" else math.isnan(page.nodata)


def test_K18_03_split_windows_archive_b_two_masks_and_partial_edges():
    # Archive B test_change_contract.py: both signs, four independent reasons for exclusion.
    a = np.full((257, 513), 100.0)
    b = a.copy()
    a[0, 0], b[0, 256] = -99, -99
    a[256, 0], b[256, 256] = np.inf, -np.inf
    a[0, 512], b[255, 256] = np.nan, -99
    b[255, 254], b[256, 512] = 140, 60
    files = [
        scene(a, -0.5, "前期", ((255, 255), (255, 256))),
        scene(b, -0.5, "后期", ((0, 512), (256, 511))),
    ]
    result = execute("rs.change", {"band": 2, "threshold": 20}, files).result
    codes, delta = grids(result)
    expected = np.zeros(a.shape, dtype="uint8")
    for point in ((0, 0), (256, 0), (255, 255), (0, 256), (256, 256), (256, 511), (0, 512), (255, 256)):
        expected[point] = 255
    expected[255, 254], expected[256, 512] = 2, 1
    diff = np.zeros(a.shape)
    diff[expected == 255] = np.nan
    diff[255, 254], diff[256, 512] = -20, 20
    np.testing.assert_array_equal(codes, expected)
    np.testing.assert_array_equal(delta, diff)
    assert result["stats"]["windows"] == 6 and result["stats"]["invalid"] == 8
    assert [r["pixels"] for r in result["validity"]["rows"]] == [a.size - 8, 3, 3, 2]


def test_K01_05_K18_03_recorded_calibration_after_threshold_edit_and_reopen(tmp_path):
    path = tmp_path / "两期.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    files = neighbors(-0.5)[0]
    first = run(app, k, "比较两期影像，第2波段，阈值1", files)["current"]
    assert first["bandMetadata"]["before"]["offset"] == 12
    assert any("偏移" in line and "12" in line for line in first["notices"])
    app = Service(Project(path))
    updated = run(app, k, "阈值改成2")["current"]
    assert updated["version"] == 2 and updated["bandMetadata"] == first["bandMetadata"]
    for v in (1, 2):
        with ZipFile(io.BytesIO(app.db.raster(k, v, archive=True))) as z:
            assert tags(z.read("change.tif"))["threshold"] == str(v)
    assert run(app, k, "撤销")["current"] == first
