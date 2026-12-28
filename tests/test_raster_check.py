"""Read-only TIFF inspection from the registry, CLI and ongoing conversations."""

import base64
import hashlib
import io

import numpy as np
import pytest
import tifffile as tif
from sa_agent.work import Service
from sa_spec.models import File
from sa_tools.project import Project
from sa_tools.registry import execute
from test_cli import invoke
from test_ndvi import scene
from test_service import ready


@pytest.mark.parametrize("planar", ["separate", "contig"])
def test_K01_02_K01_03_grid_and_missing_samples(planar):
    file = scene(planar=planar, red=[[1, -99], [0, 4]], mask=[[True, True], [True, False]])
    original = file.content
    reply = execute("data.check", {}, [file])
    assert reply.outcome == "unchanged" and reply.result["issues"] == []
    info = reply.result["layers"][0]
    assert info["crs"] == 4547 and info["bounds"] == [500000, 3320980, 500020, 3321000]
    assert info["cellSize"] == [10, 10] and info["invalidSamples"] == 3
    report = reply.result["bands"]
    assert report["sha256"] == hashlib.sha256(base64.b64decode(original)).hexdigest()
    assert [b["stats"]["valid"] for b in report["layers"]] == [3, 2]
    assert report["selected"] == {"red_band": 2, "nir_band": 1}
    assert file.content == original


@pytest.mark.parametrize("opts", [{"geo": False}, {"code": 4526}, {"code": 3857}])
def test_K01_03_missing_or_unsupported_grid(opts):
    reply = execute("data.check", {}, [scene(**opts)])
    assert reply.result["issues"] == ["grid"] and "crs" not in reply.result["layers"][0]
    assert len(reply.result["bands"]["layers"]) == 2
    assert execute("rs.ndvi", {}, [scene(**opts)]).error == "grid"


def test_K01_02_single_layer_and_empty_layer():
    src = io.BytesIO()
    tif.imwrite(src, np.array([[1, 2], [3, 4]], dtype="uint16"), metadata=None)
    file = File(name="高程.TIFF", content=base64.b64encode(src.getvalue()).decode())
    reply = execute("data.check", {}, [file])
    assert reply.result["bands"]["layers"][0]["stats"]["mean"] == 2.5
    assert reply.result["issues"] == ["grid"]
    assert execute("rs.bands", {}, [file]).error == "raster"
    empty = scene(red=[[-99, -99], [-99, -99]])
    assert execute("data.check", {}, [empty]).result["issues"] == ["raster_empty"]
    assert not execute("data.check", {}, [empty, file]).result


def test_K03_06_check_cli(tmp_path):
    file = tmp_path / "有空格的 影像.tif"
    file.write_bytes(base64.b64decode(scene().content))
    status, response = invoke("data.check", "--params", "{}", "--input", str(file))
    assert status == 0 and response["results"][0]["result"]["layers"][0]["crs"] == 4547


@pytest.mark.parametrize("words", ["这份数据有什么问题", "检查这张影像", "影像体检"])
def test_K01_03_K18_04_check_before_and_after_result(tmp_path, words):
    app = Service(Project(tmp_path / "栅格.smartapp"))
    k = app.db.create()
    app.submit(k, words, [scene()])
    state = ready(app, k)
    answer = state["entries"][-1]["answer"]
    assert "EPSG:4547" in answer and "10 × 10" in answer and not state["current"]
    app.submit(k, "算一下植被指数", [])
    assert ready(app, k)["current"]["version"] == 1
    app.submit(k, words, [])
    after = ready(app, k)
    assert after["current"]["version"] == 1 and after["entries"][-1]["answer"] == answer
