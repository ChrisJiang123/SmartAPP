"""Broken spatial metadata remains inspectable without guessing a replacement CRS."""

import base64
import io

import pytest
import tifffile as tif
from sa_tools.registry import execute
from test_ndvi import scene
from test_strip_grid import scaled


def misplaced(code, west):
    item = scene(code=code)
    buffer = io.BytesIO(base64.b64decode(item.content))
    with tif.TiffFile(buffer, mode="r+") as dataset:
        dataset.pages[0].tags[33922].overwrite((0.0, 0.0, 0.0, west, 3321000.0, 0.0))
    return item.model_copy(update={"content": base64.b64encode(buffer.getvalue()).decode()})


@pytest.mark.parametrize(
    "file,terms",
    [
        (scene(geo=False), ("缺少", "定位")),
        (scene(code=3857), ("EPSG:3857", "投影")),
        (scene(code=4326), ("EPSG:4326", "投影")),
        (scene(code=4526), ("EPSG:4526", "带号 38")),
        (scene(code=4498), ("EPSG:4498", "带号 20")),
        (misplaced(4547, 38500000), ("EPSG:4547", "不带带号")),
        (misplaced(4509, 20500000), ("EPSG:4509", "不带带号")),
        (misplaced(4547, 990000), ("EPSG:4547", "适用范围")),
        (scaled(1e-12, 500), ("东西", "范围")),
        (scaled(500, 1e-12), ("南北", "范围")),
        (scaled(-10, 10), ("像元大小",)),
        (scene(code=0), ("投影编号",)),
    ],
)
def test_K01_03_K18_03_same_grid_reason_for_preview_check_and_ndvi(file, terms):
    source = file.content
    answer = execute("rs.ndvi", {}, [file])
    assert answer.error == "grid" and not answer.result
    assert len(answer.notices) == 1
    detail = answer.notices[0]
    assert all(t in detail for t in terms)
    assert "3321000" not in detail and "500000" not in detail
    for name in ["data.summary", "data.check"]:
        report = execute(name, {}, [file])
        assert report.outcome == "unchanged" and report.result["issues"] == ["grid"]
        layer = report.result["layers"][0]
        assert not {"crs", "bounds", "cellSize"}.intersection(layer)
        assert layer["detail"] == detail
        if name == "data.check":
            assert detail in report.notices and len(report.result["bands"]["layers"]) == 2
        else:
            assert detail in report.result["summary"]
    assert file.content == source


@pytest.mark.parametrize("index,period", [(0, "前期"), (1, "后期")])
@pytest.mark.parametrize(
    "name,params", [("rs.check_pair", {"band": 1}), ("rs.change", {"band": 1, "threshold": 1})]
)
def test_K18_03_bad_grid_identifies_which_scene_to_replace(index, period, name, params):
    files = [scene(), scene()]
    files[index] = scene(code=4526)
    reply = execute(name, params, files)
    assert reply.error == "grid" and not reply.result
    assert len(reply.notices) == 1 and reply.notices[0].startswith(period)
    assert "带号 38" in reply.notices[0]
