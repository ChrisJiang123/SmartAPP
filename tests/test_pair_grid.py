"""Read both headers first. No automatic grid resampling or calibration."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import Q, single
from test_lineage import run
from test_ndvi import scene


def misaligned():
    return [single([[1, 2], [3, 4]]), single([[1, 2, 3]], west=500001, name="后期.tif")]


def test_K18_03_K01_03_pair_alignment_before_pixels_and_message(tmp_path, monkeypatch):
    def bad(*args):
        pytest.fail("should not read unaligned pixels")

    monkeypatch.setattr("sa_data.change.read_band", bad)
    r = execute("rs.change", Q, misaligned())
    assert r.error == "pair_grid" and not r.result
    detail = r.notices[0]
    assert "2×2" in detail and "3×1" in detail and "500000" in detail and "500001" in detail
    assert "分辨率" not in detail and "坐标系" not in detail
    app = Service(Project(tmp_path / "对齐.smartapp"))
    k = app.db.create()
    state = run(app, k, "比较两期影像，第1波段，阈值5", misaligned())
    assert state["current"] is None and state["entries"][-1]["problems"] == r.notices


def test_K18_03_pair_crs_details():
    r = execute("rs.change", Q, [scene(), scene(code=4548)])
    assert r.error == "pair_grid" and "EPSG:4547" in r.notices[0] and "EPSG:4548" in r.notices[0]


@pytest.mark.parametrize(
    "left,right", [("mm", " mm "), ("m", "M"), (None, "m"), ("m" * 106 + "1", "m" * 106 + "2")]
)
def test_K18_03_pair_compares_exact_units_before_trimming(left, right):
    r = execute("rs.change", Q, [scene(unit=(left, "m")), scene(unit=(right, "m"))])
    assert r.error == "pair_calibration" and not r.result
    assert "单位" in r.notices[0] and "比例" not in r.notices[0]
    assert "m" * 106 not in r.notices[0]


def test_K18_03_pair_calibration_multiple_fields_and_selected_band():
    f = [scene(calibration=((1, 3), (2, 0))), scene(calibration=((2, -4), (2, 0)))]
    r = execute("rs.change", Q, f)
    assert r.error == "pair_calibration" and "比例" in r.notices[0] and "偏移" in r.notices[0]
    assert "-4" in r.notices[0] and "单位" not in r.notices[0]
    assert not execute("rs.change", Q | {"band": 2}, f).error


def test_K18_03_labels_differ_no_user_content_saved_or_invented():
    f = [scene(labels=("private_survey", "B04")), scene(labels=("private_image", "B04"))]
    r = execute("rs.change", Q, f)
    assert r.outcome == "changed" and "描述不一致" in str(r.notices) and "private" not in str(r)
    assert "描述不一致" not in str(execute("rs.change", Q | {"band": 2}, f).notices)
    assert "描述不一致" not in str(execute("rs.change", Q, [scene(labels=(None, "B04")), f[1]]).notices)


def test_K18_03_pair_xml_whitespace_matches_gdal_semantics():
    f = [scene(unit=(" m", "m")), scene(unit=("m", "m"))]
    assert not execute("rs.change", Q, f).error
    assert execute("rs.change", Q, [scene(unit=("m ", "m")), f[1]]).error == "pair_calibration"
