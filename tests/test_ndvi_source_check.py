"""An output can be internally consistent yet come from a different scene."""

import base64
import math

import numpy as np
import pytest
from sa_agent.work import Service
from sa_data import ndvi
from sa_tools.project import Project
from sa_tools.registry import execute
from test_lineage import run
from test_ndvi import scene


def edge_scene(*, storage="contig"):
    red = np.ones((257, 257))
    nir = np.full_like(red, 3.0)
    red[1, 2] = -99
    nir[0, 0] = 1
    nir[256, 256] = -1
    nir[15, 9] = math.nextafter(-1, 0)
    nir[75, 12] = -0.5
    nir[25, 25] = -99
    red[25, 25] = -99
    return scene(red=red, nir=nir, planar=storage)


@pytest.mark.parametrize(
    "defect",
    [
        "other",
        "swap",
        "edge",
        "hide",
        "reveal",
        "windows",
        "extra",
        "mean",
        "category",
        "counts",
        "outside",
        "minimum",
        "maximum",
        "boolean",
        "type",
        "shift",
        "infinite",
    ],
)
def test_K18_03_RS_F16_inconsistent_analysis_cannot_reach_export(monkeypatch, defect):
    normal = ndvi.calculate
    source = edge_scene()
    before = source.content

    def changed(red, nir, a, b, step):
        if defect == "other":
            nir = nir.copy()
            nir[30, 30] += 250
        if defect == "swap":
            return normal(nir, red, b, a, step)
        pixels, stats = normal(red, nir, a, b, step)
        if defect == "edge":
            pixels[256, 255] = 0.25
        if defect == "hide":
            pixels[1, 1] = np.nan
        if defect == "reveal":
            pixels[1, 2] = 0.5
        if defect == "windows":
            stats["windows"] -= 1
        if defect == "extra":
            stats["invalid_clouds"] = 1
        if defect == "mean":
            stats["mean"] = math.nextafter(stats["mean"], math.inf)
        if defect == "minimum":
            stats["min"] = 0
        if defect == "maximum":
            stats["max"] = math.nextafter(stats["max"], 0)
        if defect == "category":
            stats["zero"] += 1
            stats["unstable"] -= 1
        if defect == "counts":
            stats["redInvalid"] -= 1
            stats["nirInvalid"] += 1
        if defect == "outside":
            stats["outside"] += 1
        if defect == "boolean":
            stats["zero"] = True
        if defect == "type":
            pixels = pixels.astype("float32")
        if defect == "shift":
            pixels = pixels[::-1]
        if defect == "infinite":
            pixels[1, 2] = -np.inf
        return pixels, stats

    monkeypatch.setattr(ndvi, "calculate", changed)
    report = execute("rs.ndvi", {}, [source])
    assert report.error == "raster_review" and not report.result and report.outcome == "projectUnchanged"
    assert source.content == before


@pytest.mark.parametrize("fault", ["scale", "formula", "unit", "origin", "pixels"])
def test_K18_03_RS_F16_writer_does_not_own_its_reference(monkeypatch, fault):
    write = ndvi.geotiff

    def alter(values, plane, tags, nodata):
        if fault == "pixels":
            values[-2, -1] = 0.25
        if fault == "origin":
            plane.extent[0] += 100
        if fault == "unit":
            ndvi.ET.SubElement(tags, "Item", name="UNITTYPE", role="unittype", sample="0").text = "metre"
        if fault in ("scale", "formula"):
            name = "nir_scale" if fault == "scale" else fault
            next(e for e in tags if e.get("name") == name).text = "incorrect"
        return write(values, plane, tags, nodata)

    monkeypatch.setattr(ndvi, "geotiff", alter)
    report = execute("rs.ndvi", {}, [edge_scene(storage="separate")])
    assert report.error == "raster_review" and not report.result


def test_K18_03_RS_F16_mismatched_scene_allows_retry_without_saving_wrong_version(monkeypatch, tmp_path):
    owner = Service(Project(tmp_path / "检查.smartapp"))
    k = owner.db.create()
    initial = run(owner, k, "计算NDVI", [scene()])["current"]
    first = owner.db.raster(k, 1)
    source = edge_scene()
    other = ndvi.calculate

    def displaced(red, nir, a, b, step):
        return other(red, np.roll(nir, 1, axis=1), a, b, step)

    with monkeypatch.context() as altered:
        altered.setattr(ndvi, "calculate", displaced)
        block = run(owner, k, "计算NDVI", [source])
    assert "回读" in block["entries"][-1]["answer"] and block["current"] == initial
    assert first == owner.db.raster(k, 1)
    with pytest.raises(KeyError):
        owner.db.raster(k, 2)
    retry = run(owner, k, "计算NDVI", [source])["current"]
    assert retry["version"] == 2 and retry["stats"]["windows"] == 4
    assert owner.db.raster(k, 2) == base64.b64decode(execute("rs.ndvi", {}, [source]).result["geotiff"])
