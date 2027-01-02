"""A stored TIFF remains usable only with the corresponding index statistics."""

from contextlib import closing
from io import BytesIO

import numpy as np
import pytest
import tifffile
from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import Project
from test_lineage import run
from test_live_version import run_live
from test_ndvi import scene


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.stats.mean',90000)",
        "json_set(result,'$.stats.outside',3)",
        "json_set(result,'$.validity.rows[0].pixels',3)",
        "json_set(result,'$.pixelReport[1][2]',12.5)",
        "json_set(result,'$.extent[0]',501000,'$.extent[2]',501020)",
        "json_set(result,'$.crs',4548)",
        "json_remove(result,'$.crs')",
        "json_set(result,'$.calibration.nir.offset',10)",
        "json_set(result,'$.calibration.red.scale',0.5)",
        "json_set(result,'$.query.red_band',1,'$.query.nir_band',2)",
    ],
)
def test_K01_05_K02_02_K11_03_K18_03_restore_previous_float_index(tmp_path, edit):
    root = tmp_path / "SmartApp.smartapp"
    app = Service(Project(root))
    key = app.db.create()
    first = run(app, key, "求NDVI", [scene()])["current"]
    run(app, key, "求NDVI", [scene(red=[[2, 5], [6, 3]])])
    original = app.db.raster(key, 1)
    image = tifffile.imread(BytesIO(original))
    assert image.dtype.kind == "f"
    np.testing.assert_array_equal(image, [[0.5, 0], [-0.5, 0.5]])

    def records(db):
        return (
            [
                row[0]
                for row in db.execute("SELECT result FROM versions WHERE chat=? ORDER BY num", (key,))
            ],
            [row[0] for row in db.execute("SELECT files FROM inputs ORDER BY id")],
        )

    with closing(app.db.connect()) as db, db:
        db.execute(
            "UPDATE chats SET entries=json_remove(entries,'$[0].resultStamp','$[1].resultStamp') WHERE id=?",
            (key,),
        )
        db.execute("UPDATE versions SET result=" + edit + " WHERE chat=? AND num=2", (key,))
        saved = records(db)
    url = f"/api/chats/{key}"
    api = create_app(tmp_path, "http://testserver", "local-test")
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}
    with TestClient(api, headers=headers) as client:
        blocked = client.get(url).raise_for_status().json()
        assert blocked["current"]["unavailable"] and "撤销" in blocked["viewWarning"]
        assert client.get(url + "/version/2").status_code == 409
        assert client.get(url + "/version/2/raster").status_code == 409
        assert client.get(url + "/version/1/raster").raise_for_status().content == original
        assert run_live(client, url, "撤销")["current"] == first
        assert run_live(client, url, "重做")["current"] == first

    reopened = Service(Project(root))
    assert reopened.state(key, strict_result=True)["current"] == first
    assert reopened.db.raster(key, 1) == original
    with closing(reopened.db.connect()) as db:
        assert records(db) == saved
