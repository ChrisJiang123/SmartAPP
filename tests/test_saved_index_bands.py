"""Compare both original and reviewed assignments to the exported index metadata."""

import hashlib
from contextlib import closing
from io import BytesIO

import pytest
import tifffile as tif
from sa_agent.work import Service
from sa_tools.project import Project
from test_legacy_index_range import invalid_index, old_index
from test_lineage import run
from test_ndvi import scene
from test_reviewed_bands import REVIEW


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.calibration.nir.scale',2)",
        "json_set(result,'$.calibration.red.offset',5)",
        "json_set(result,'$.calibration.nir.offset',json('false'))",
        "json_set(result,'$.calibration.red.band',2.0)",
        "json_set(result,'$.query.red_band',1,'$.query.nir_band',2)",
        (
            "json_set(result,'$.calibration.red.band',1,'$.calibration.nir.band',2,"
            "'$.query.red_band',1,'$.query.nir_band',2)"
        ),
        "json_remove(result,'$.calibration.red')",
        "json_set(result,'$.labelledBands',json('{\"red_band\":1,\"nir_band\":2}'))",
    ],
)
def test_K01_05_K07_06_K18_03_reject_inconsistent_roles_and_adjustments(tmp_path, edit):
    invalid_index(tmp_path, edit)


def test_K01_05_K07_06_K18_03_keep_reviewed_band_order_and_calibration(tmp_path):
    app = Service(Project(tmp_path / "人工复查.smartapp"))
    key = app.db.create()
    file = scene(calibration=[(0.125, 0.25), (0.125, 0.25)])
    first = run(app, key, REVIEW, [file])["current"]
    assert first["query"]["red_band"] == 1 and first["labelledBands"]["red_band"] == 2
    image = app.db.raster(key, 1)
    old_index(app.db, key, 1, "result")
    assert app.state(key, strict_result=True)["current"] == first
    assert app.db.raster(key, 1) == image
    for order in ('{"red_band":2,"nir_band":1}', '{"nir_band":1,"red_band":2}'):
        old_index(app.db, key, 1, f"json_set(result,'$.labelledBands',json('{order}'))")
        assert app.state(key, strict_result=True)["current"] == first
    old_index(app.db, key, 1, "json_remove(result,'$.labelledBands')")
    assert app.state(key, strict_result=True)["current"]["unavailable"]


def test_K01_05_K07_06_K18_03_read_first_writer_without_method_tags(tmp_path):
    app = Service(Project(tmp_path / "早期说明.smartapp"))
    key = app.db.create()
    run(app, key, "求NDVI", [scene()])
    # Initial writer (584bed5) preceded the formula and method annotations.
    metadata = (
        '<GDALMetadata><Item name="DESCRIPTION" sample="0" role="description">NDVI</Item>'
        '<Item name="red_band">2</Item><Item name="red_scale">1.0</Item>'
        '<Item name="red_offset">0.0</Item><Item name="nir_band">1</Item>'
        '<Item name="nir_scale">1.0</Item><Item name="nir_offset">0.0</Item></GDALMetadata>'
    )
    stream = BytesIO(app.db.raster(key, 1))
    with tif.TiffFile(stream, mode="r+") as file:
        file.pages[0].tags[42112].overwrite(metadata)
    raw = stream.getvalue()
    digest = hashlib.sha256(raw).hexdigest()
    with closing(app.db.connect()) as db, db:
        db.execute("INSERT INTO rasters(sha256,content) VALUES(?,?)", (digest, raw))
        db.execute(
            "UPDATE chats SET entries=json_remove(entries,'$[0].layerStamp','$[0].resultStamp') WHERE id=?",
            (key,),
        )
        db.execute(
            "UPDATE versions SET result=json_set(result,'$.rasterId',?) WHERE chat=?", (digest, key)
        )
    assert app.db.raster(key, 1) == raw
    old_index(app.db, key, 1, "json_set(result,'$.calibration.red.scale',0.01)")
    assert app.state(key, strict_result=True)["current"]["unavailable"]
