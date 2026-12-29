"""Compare the selected layers' calibration at inspection with actual analysis."""

import pytest
from sa_agent.work import Service
from sa_data import bands, ndvi
from sa_spec import zh
from sa_tools.project import Project
from sa_tools.registry import execute
from test_lineage import run
from test_ndvi import scene

BAD = [
    {"calibration": ((0, 0), (1, 0))},
    {"unit": ("DN", "reflectance")},
    {"unit": ("A" * 100 + "1", "A" * 100 + "2")},
]


@pytest.mark.parametrize("options", BAD)
@pytest.mark.parametrize("auto", [True, False])
def test_RS_F02_K18_03_invalid_pair_has_the_same_issue_without_reading_pixels(
    monkeypatch, options, auto
):
    def forbidden(*args, **kwargs):
        pytest.fail("已知层号时只应读取元数据")

    monkeypatch.setattr(bands, "samples", forbidden)
    monkeypatch.setattr(ndvi, "samples", forbidden)
    f = scene(labels=("NIR", "Red") if auto else ("", ""), **options)
    query = {} if auto else {"red_band": 2, "nir_band": 1}
    pre = execute("rs.bands", query, [f])
    calc = execute("rs.ndvi", query, [f])
    assert calc.error == "calibration" and not calc.result
    assert not pre.error and pre.result["issues"] == [calc.error]
    assert pre.result["selected"] == {"red_band": 2, "nir_band": 1} and len(pre.result["layers"]) == 2
    assert zh.ERRORS[calc.error] in pre.notices
    assert "calibration" not in pre.result


def test_RS_F02_K18_03_good_pair_preserves_scale_and_offset_per_role():
    f = scene(calibration=((0.2, -1), (0.4, 2)), unit=("reflectance", "reflectance"))
    review = execute("rs.bands", {}, [f])
    result = execute("rs.ndvi", {}, [f])
    assert not review.error and not result.error
    assert review.result["calibration"] == result.result["calibration"]
    assert review.result["calibration"]["red"]["scale"] == 0.4
    assert review.result["calibration"]["nir"]["offset"] == -1


def test_K01_02_RS_F02_report_map_and_calibration_problems_together(tmp_path):
    f = scene(geo=False, unit=("DN", "reflectance"))
    for name in ("rs.bands", "data.check"):
        reviewed = execute(name, {}, [f])
        assert not reviewed.error
        assert reviewed.result["issues"] == ["grid", "calibration"]
        assert zh.ERRORS["calibration"] in reviewed.notices
        assert zh.RASTER_POSITION_MISSING in reviewed.notices
    service = Service(Project(tmp_path / "波段.smartapp"))
    k = service.db.create()
    reply = run(service, k, "查看波段", [f])
    answer = reply["entries"][-1]
    assert not reply["current"] and reply["pending"]
    assert "定标" in answer["answer"] and answer["bands"]["selected"]
    assert zh.ERRORS["calibration"] in answer["notices"]
    assert not run(service, k, "计算 NDVI")["current"]


def test_K01_02_RS_F02_different_units_without_a_selected_pair_are_not_an_issue():
    f = scene(labels=("", ""), unit=("DN", "reflectance"))
    for command in ("rs.bands", "data.check"):
        review = execute(command, {}, [f])
        assert not review.error and not review.result.get("issues")
        assert zh.ERRORS["calibration"] not in review.notices
    assert execute("rs.bands", {"red_band": 2, "nir_band": 1}, [f]).result["issues"] == ["calibration"]


def test_K01_02_RS_F02_keep_missing_pixels_and_projection_in_the_summary():
    f = scene(red=[[-99, -99], [-99, -99]], geo=False, unit=("DN", "reflectance"))
    result = execute("data.check", {}, [f]).result
    assert result["issues"] == ["grid", "calibration", "raster_empty"]
    assert result["layers"][0]["issues"] == result["issues"]
    assert result["summary"].count("。") <= 3
    for term in ("投影", "第 2 层", "定标"):
        assert term in result["summary"]
