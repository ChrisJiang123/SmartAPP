"""Two maps with identical extrema still have independent means and downloads."""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_lineage import run
from test_live_version import run_live
from test_ndvi import scene


@pytest.mark.parametrize("early", [False, True])
def test_K01_05_K02_02_K11_03_K18_03_do_not_reuse_previous_index_mean(tmp_path, early):
    db = Project(tmp_path / "SmartApp.smartapp")
    service = Service(db)
    key = db.create()
    first = run(service, key, "求NDVI", [scene()])["current"]
    other = scene(red=[[1, 2], [3, 12]], nir=[[3, 2], [1, 4]])
    second = run(service, key, "求NDVI", [other])["current"]
    for record, mean in ((first, 0.125), (second, -0.125)):
        stats = record["stats"]
        assert (stats["min"], stats["max"], stats["valid"], stats["mean"]) == (-0.5, 0.5, 4, mean)
    images = [db.raster(key, number) for number in (1, 2)]
    assert images[0] != images[1]
    with closing(db.connect()) as conn, conn:
        conn.execute(
            "UPDATE chats SET entries=json_remove(entries,'$[0].resultStamp','$[1].resultStamp') WHERE id=?",
            (key,),
        )
        if early:
            conn.execute(
                "UPDATE chats SET entries=json_remove(entries,'$[0].layerStamp','$[1].layerStamp') WHERE id=?",
                (key,),
            )
    assert db.raster(key, 2) == images[1]
    with closing(db.connect()) as conn, conn:
        conn.execute(
            "UPDATE versions SET result=json_set(result,'$.stats.mean',0.125) WHERE chat=? AND num=2",
            (key,),
        )
        damaged = conn.execute("SELECT result FROM versions WHERE chat=? AND num=2", (key,)).fetchone()[
            0
        ]
    assert execute("project.audit", {}, [], workspace=ProjectRef(db.path, key)).error == "integrity"
    api = create_app(tmp_path, "http://testserver", "local-test")
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}
    url = f"/api/chats/{key}"
    with TestClient(api, headers=headers) as client:
        assert client.get(url).raise_for_status().json()["current"]["unavailable"]
        assert client.get(url + "/version/2").status_code == 409
        assert client.get(url + "/version/2/raster").status_code == 409
        for message in ("撤销", "重做"):
            assert run_live(client, url, message)["current"] == first
        assert client.get(url + "/version/1/raster").raise_for_status().content == images[0]
    with closing(db.connect()) as conn:
        assert (
            conn.execute("SELECT result FROM versions WHERE chat=? AND num=2", (key,)).fetchone()[0]
            == damaged
        )
        assert {row[0] for row in conn.execute("SELECT content FROM rasters")} == set(images)
