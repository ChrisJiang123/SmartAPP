"""Use the GDAL band-unit convention for both NDVI channels and all three entry points."""

import base64

import pytest
from sa_agent.work import Service
from sa_spec import zh
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_lineage import run
from test_ndvi import scene
from test_ndvi_archive import check_archive


@pytest.mark.parametrize("other", ["m ", "m\t", "m\n", "M", "\u00a0m", "m\u00a0", "m" + " " * 100])
def test_K18_03_RS_F02_different_declared_units_never_get_merged(other):
    sample = scene(unit=("m", other))
    result = execute("rs.ndvi", {}, [sample])
    assert result.error == "calibration" and not result.result
    for name in ("data.check", "rs.bands"):
        check = execute(name, {}, [sample])
        assert check.result["issues"] == ["calibration"] and zh.ERRORS["calibration"] in check.notices


@pytest.mark.parametrize(
    "nir,red,unit",
    [("m", " m", "m"), ("m", "\tm", "m"), (" mm ", "mm ", "mm "), ("   ", None, None), ("m", "m", "m")],
)
def test_K18_03_RS_F02_match_xml_reader_before_comparing_units(tmp_path, nir, red, unit):
    f = scene(unit=(nir, red))
    checked = execute("rs.bands", {}, [f])
    assert not checked.error and not checked.result.get("issues")
    calibration = checked.result["calibration"]
    assert calibration["nir"]["unit"] == calibration["red"]["unit"] == unit
    service = Service(Project(tmp_path / "原始单位.smartapp"))
    k = service.db.create()
    result = run(service, k, "计算 NDVI", [f])["current"]
    assert result["calibration"] == calibration
    package = execute("rs.ndvi_archive", {}, [], workspace=ProjectRef(service.db.path, k))
    assert not package.error
    row = check_archive(base64.b64decode(package.result["archive"]), service.db.raster(k, 1), result)
    assert float(row["mean"]) == 0.125
