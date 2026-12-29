"""A synthetic image must be recognised from all four planes, independently of metadata."""

import base64
import io
from zipfile import ZipFile

import numpy as np
import pytest
import tifffile
from sa_agent.work import Service
from sa_data import sample_raster
from sa_spec.models import File
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_lineage import run


def four_layers(data, labels=True, planar="separate"):
    stream = io.BytesIO()
    meta = (
        "<GDALMetadata>"
        + "".join(
            f'<Item name="DESCRIPTION" role="description" sample="{i}">{name}</Item>'
            for i, name in enumerate(["Blue", "Green", "Red", "NIR"])
            if labels
        )
        + "</GDALMetadata>"
    )
    tags = [
        (33550, "d", 3, (10.0, 10.0, 0.0), False),
        (33922, "d", 6, (0.0, 0.0, 0.0, 500000.0, 3321000.0, 0.0), False),
        (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
        (42112, "s", 0, meta, False),
        (42113, "s", 0, "-9999", False),
    ]
    tifffile.imwrite(
        stream,
        data if planar == "separate" else np.moveaxis(data, 0, -1),
        metadata=None,
        photometric="minisblack",
        planarconfig=planar,
        compression="deflate",
        extratags=tags,
    )
    return File(name="四层影像.tif", content=base64.b64encode(stream.getvalue()).decode())


@pytest.fixture
def values(monkeypatch):
    pixels = np.arange(1, 61, dtype=np.int16).reshape(4, 3, 5)
    pixels[2, 0, 1] = -9999
    expected = tuple(
        sample_raster.plane_digest(np.where(plane == -9999, np.nan, plane)) for plane in pixels
    )
    monkeypatch.setattr(sample_raster, "INDEX", {(3, 5): expected})
    return pixels


@pytest.mark.parametrize("planar", ["separate", "contig"])
def test_K18_03_RS_F02_all_layers_and_nodata_are_part_of_example_evidence(values, planar):
    reply = execute("rs.ndvi", {}, [four_layers(values, planar=planar)])
    assert not reply.error and reply.result["sampleScenes"] == {"image": "ndvi"} and reply.result["demo"]
    assert reply.result["query"]["red_band"] == 3 and reply.result["query"]["nir_band"] == 4
    assert any("示例" in note for note in reply.notices)
    for i in range(4):
        copy = values.copy()
        copy[i, 0, 1] += 1
        altered = execute("rs.ndvi", {}, [four_layers(copy, planar=planar)])
        assert not altered.error and not altered.result.get("sampleScenes")


def test_K18_03_RS_F02_missing_labels_still_ask_and_example_must_use_documented_pair(values):
    source = four_layers(values, labels=False)
    empty = execute("rs.ndvi", {}, [source])
    assert not empty.error and not empty.result["bands"]["selected"]
    assert "geotiff" not in empty.result
    wrong = execute("rs.ndvi", {"red_band": 1, "nir_band": 2}, [source])
    assert wrong.error == "ndvi_example_bands" and not wrong.result
    right = execute("rs.ndvi", {"red_band": 3, "nir_band": 4}, [source])
    assert not right.error and right.result["demo"]


def test_K18_03_K01_04_reopen_recompute_and_mark_example_package(tmp_path, values):
    project = Project(tmp_path / "查看影像.smartapp")
    key = project.create()
    saved = run(Service(project), key, "计算植被指数", [four_layers(values)])
    assert saved["current"]["demo"] and "示例" in saved["entries"][-1]["answer"]
    ref = ProjectRef(project.path, key)
    assert ref.trace(None)[0]["sampleScenes"] == {"image": "ndvi"}
    pack = execute("rs.ndvi_archive", {}, [], workspace=ref)
    assert not pack.error
    with ZipFile(io.BytesIO(base64.b64decode(pack.result["archive"]))) as z:
        assert "示例" in z.read("sample.txt").decode("utf-8-sig")
