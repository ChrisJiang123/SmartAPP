"""Two different headers must never silently choose a pixel area or map extent."""

import pytest
from sa_tools.registry import execute
from test_change import Q
from test_raster_nodata import raster
from test_zonal import PARAMS, parcels

OTHER_KEYS = (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4548)


@pytest.mark.parametrize(
    ("extras", "term"),
    [
        ([(33550, "d", 3, (100.0, 100.0, 0.0), False)], "像元大小"),
        ([(33922, "d", 6, (0.0, 0.0, 0.0, 510000.0, 3321000.0, 0.0), False)], "定位点"),
        ([(34735, "H", 16, OTHER_KEYS, False)], "坐标系"),
        ([(274, "H", 1, 1, False), (274, "H", 1, 4, False)], "方向"),
    ],
)
def test_K02_02_K18_03_RS_D04_no_guess_and_still_inspect_unrelated_fields(extras, term):
    source = raster(extra=extras, name="后期.tif")
    original = source.content
    for command in ("data.summary", "data.check"):
        report = execute(command, {}, [source])
        layer = report.result["layers"][0]
        assert report.result["issues"] == ["grid"] and layer["issues"] == ["grid"]
        assert not set(layer) & {"crs", "bounds", "cellSize"}
        assert term in layer["detail"] and "重复" in layer["detail"]
        if command == "data.check":
            assert report.result["bands"]["layers"][0]["stats"]["valid"] == 4
    pair = raster(extra=extras, values=(((0, 10), (32, 11)), ((7, 2), (8, 14))))
    report = execute("rs.bands", {}, [pair])
    assert report.result["issues"] == ["grid"] and term in report.result["detail"]
    for op, query, inputs in (
        ("rs.ndvi", {}, [pair]),
        ("rs.check_pair", {"band": 1}, [raster(), source]),
        ("rs.change", Q, [raster(), source]),
        ("rs.zonal", PARAMS, [raster(), source, parcels([(0, -20, 20, 0)])]),
    ):
        reply = execute(op, query, inputs)
        assert reply.error == "grid" and not reply.result
        assert term in reply.notices[0] and "重复" in reply.notices[0]
        if len(inputs) > 1:
            assert reply.notices[0].startswith("后期")
    assert source.content == original


def test_K18_03_unique_grid_preserves_known_change_at_zero_and_pixel_area():
    after = raster(extra=[(274, "H", 1, 1, False)], name="后期.tif", values=((10, 10), (32, 11)))
    reply = execute("rs.change", Q, [raster(), after])
    assert not reply.error and reply.result["crs"] == 4547
    assert reply.result["extent"] == [500000, 3320980, 500020, 3321000]
    assert reply.result["stats"]["changed"] == 1 and reply.result["stats"]["area"] == 100
