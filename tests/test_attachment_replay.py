"""Run the full attachment set using the authenticated desktop endpoint."""

from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_attachment_summary import clean, defects


def check_desktop_summaries(client):
    endpoint = "/api/attachments/summary"
    before = client.get("/api/chats").raise_for_status().json()
    counts = {"dirty": 0, "clean": 0}

    def read(inputs):
        reply = client.post(
            endpoint, json={"files": [f.model_dump(exclude_none=True) for f in inputs]}
        ).raise_for_status()
        assert reply.headers["cache-control"] == "no-store"
        assert reply.json()["summary"]
        return reply.json()

    for inputs, expected in clean():
        doc = read(inputs)
        assert not doc["issues"]
        assert [(v["format"], v["count"], v.get("crs")) for v in doc["layers"]] == expected
        assert all(len(v["bounds"]) == 4 and "范围" in v["summary"] for v in doc["layers"])
        counts["clean"] += 1
    for inputs, issue in defects():
        doc = read(inputs)
        assert issue in doc["issues"]
        counts["dirty"] += 1
    assert counts == {"clean": 30, "dirty": 15}
    assert client.get("/api/chats").raise_for_status().json() == before
    return counts


def test_K01_02_K01_03_summary_with_existing_project_and_pending_data(tmp_path):
    from test_csv_points import table
    from test_gis import files
    from test_lineage import run

    app = create_app(tmp_path, "http://testserver", "unit")
    svc = app.state.service
    k = svc.db.create()
    run(svc, k, "500米", files())
    state = run(svc, k, "转成经纬度", [table("点号,X,Y\n点,3320000,500000")])
    assert state["pending"] and state["current"]["version"] == 1
    with TestClient(
        app, headers={"origin": "http://testserver", "authorization": "Bearer unit"}
    ) as client:
        check_desktop_summaries(client)
    reopened = create_app(tmp_path, "http://testserver", "unit").state.service
    assert reopened.state(k) == state
    run(reopened, k, "NE")
    assert run(reopened, k, "EPSG:4547")["current"]["version"] == 2
