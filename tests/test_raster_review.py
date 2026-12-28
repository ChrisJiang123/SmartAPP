"""Readback checks for stored raster grids, cells, masks and selected bands."""

import base64
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
import pytest
import tifffile as tif
from sa_agent.work import Service
from sa_data import change, ndvi
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import Q, pair
from test_lineage import run
from test_ndvi import scene


def test_K03_04_failed_readback_cannot_replace_current_version(monkeypatch, tmp_path):
    owner = Service(Project(tmp_path / "计算.smartapp"))
    key = owner.db.create()
    first = run(owner, key, "计算NDVI", [scene()])["current"]
    assert first["readback"]["grids"] == 1
    payload = owner.db.raster(key, 1)
    monkeypatch.setattr(ndvi, "geotiff", lambda *_: b"invalid")
    failed = run(owner, key, "计算NDVI", [scene()])
    assert failed["current"] == first and "回读" in failed["entries"][-1]["answer"]
    assert owner.db.raster(key, 1) == payload
    with pytest.raises(KeyError):
        owner.db.raster(key, 2)


def tags(raw):
    with tif.TiffFile(BytesIO(raw)) as file:
        return {e.attrib["name"]: e.text for e in ET.fromstring(file.pages[0].tags[42112].value)}


def test_K18_03_RS_D04_formula_and_full_grid_review():
    y, x = np.indices((263, 521))
    n = (x + y).astype(float)
    n[0:256, 0:256] = -99
    result = execute("rs.ndvi", {}, [scene(red=np.ones(n.shape), nir=n)]).result
    info = tags(base64.b64decode(result["geotiff"]))
    assert info["formula"] == "(nir - red) / (nir + red)" and info["method"] == "ndvi/1"
    assert info["nir_band"] == "1" and info["red_band"] == "2"
    assert result["readback"] == {"grids": 1, "pixels": 263 * 521, "tiles": 6}
    result = execute("rs.change", Q, pair()).result
    assert result["readback"] == {"grids": 2, "pixels": 16, "tiles": 2}
    with ZipFile(BytesIO(base64.b64decode(result["archive"]))) as z:
        assert tags(z.read("difference.tif"))["formula"] == "(after - before) * common_scale"
        assert tags(z.read("change.tif"))["classes"].startswith("0 stable, 1 increase")


@pytest.mark.parametrize("job", ["ndvi", "change", "difference"])
@pytest.mark.parametrize("defect", ["crs", "origin", "type", "nodata", "value", "metadata", "truncated"])
def test_K18_02_modified_export_is_not_stored(monkeypatch, job, defect):
    module = ndvi if job == "ndvi" else change
    original = module.geotiff

    def fake(values, plane, tags, nodata):
        if job != "ndvi" and (values.dtype == np.uint8) != (job == "change"):
            return original(values, plane, tags, nodata)
        if defect == "value":
            values = values.copy()
            values[-1, -1] = 11
        elif defect == "nodata":
            nodata = "0"
        elif defect == "type":
            values = values.astype("float32")
        elif defect == "metadata":
            tags = ET.fromstring(ET.tostring(tags))
            tags[0].text = "wrong"
        elif defect == "origin":
            plane = ndvi.Grid(plane.code, [v + 1 for v in plane.extent], plane.dx, plane.dy)
        elif defect == "crs":
            plane = ndvi.Grid(4548, plane.extent, plane.dx, plane.dy)
        raw = original(values, plane, tags, nodata)
        return raw[:32] if defect == "truncated" else raw

    monkeypatch.setattr(module, "geotiff", fake)
    reply = execute("rs.ndvi", {}, [scene()]) if job == "ndvi" else execute("rs.change", Q, pair())
    assert reply.error == "raster_review" and not reply.result and reply.outcome == "projectUnchanged"
