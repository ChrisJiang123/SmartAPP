"""Review just the requested revision without changing a historical drawing."""

import hashlib
import json
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import Project
from test_change import pair
from test_legacy_zone_rows import unstamped, zone_map
from test_lineage import run
from test_live_version import run_live
from test_zonal import parcels
from test_zonal_lookup import ZONAL_ASK


@pytest.mark.parametrize("top", [0, -1])
def test_K01_05_K07_06_K18_03_keep_clipped_islands_and_hole(tmp_path, top):
    # The second island either touches the top edge or overlaps it by one metre.
    source = parcels([(-10, -30, 15, 10), (40, -20, 55, 0)])
    data = json.loads(source.content)
    geom = data["features"][-1]["geometry"]
    geom["coordinates"].append(
        [[500001, 3320999], [500001, 3320998], [500002, 3320998], [500001, 3320999]]
    )
    y = 3321000 + top
    island = [[500020, y], [500025, y], [500025, 3321005], [500020, 3321005], [500020, y]]
    geom.update(type="MultiPolygon", coordinates=[geom["coordinates"], [island]])
    source.content = json.dumps(data)
    service = Service(Project(tmp_path / "多部件.smartapp"))
    key = service.db.create()
    first = run(service, key, ZONAL_ASK, [*pair(), source])["current"]
    zone = first["zonal"]
    assert zone["rows"][0]["gridArea"] == 299.5 - 5 * top
    assert zone["rows"][1]["status"] == "outside_grid"
    (outline,) = zone["parcels"]
    assert outline["geometry"]["type"] == ("MultiPolygon" if top else "Polygon")
    unstamped(service, key, lambda z: None)
    assert service.state(key, strict_result=True)["current"] == first
    assert hashlib.sha256(service.db.raster(key, 1, archive=True)).hexdigest() == first["rasterId"]


def test_K01_05_K07_06_K18_03_reopen_only_the_consistent_outline(tmp_path):
    service, key, first = zone_map(tmp_path / "SmartApp.smartapp")
    run(service, key, "阈值改成4")
    with closing(service.db.connect()) as db, db:
        db.execute(
            "UPDATE chats SET entries=json_remove(entries,'$[0].resultStamp','$[1].resultStamp') WHERE id=?",
            (key,),
        )
        result = json.loads(
            db.execute("SELECT result FROM versions WHERE chat=? AND num=2", (key,)).fetchone()[0]
        )
        a, b = result["zonal"]["parcels"][-2:]
        a["geometry"], b["geometry"] = b["geometry"], a["geometry"]
        db.execute("UPDATE versions SET result=? WHERE chat=? AND num=2", (json.dumps(result), key))

    def originals():
        with closing(service.db.connect()) as db:
            return db.execute(
                "SELECT v.result,i.files FROM versions v JOIN inputs i ON v.dataset=i.id WHERE v.chat=? ORDER BY v.num",
                (key,),
            ).fetchall()

    before = originals()
    url = f"/api/chats/{key}"
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}
    api = create_app(tmp_path, "http://testserver", "local-test")
    with TestClient(api, headers=headers) as client:
        assert client.get(url + "/version/2").status_code == 409
        assert client.get(url + "/version/2/raster?archive=true").status_code == 409
        restored = client.get(url + "/version/1/raster?archive=true").raise_for_status().content
        assert hashlib.sha256(restored).hexdigest() == first["rasterId"]
        assert run_live(client, url, "撤销")["current"] == first
        assert run_live(client, url, "重做")["current"] == first
        entry = run_live(client, url, "地块5变化了多少")["entries"][-1]
        assert entry["parcelLookup"]["zone"]["area"] == 100
        assert entry["parcelLookup"]["version"] == 1 and "100" in entry["answer"]
    assert service.state(key, strict_result=True)["current"] == first
    assert len(before) == 2 and originals() == before
