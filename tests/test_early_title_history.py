"""Keep the two saved layers and continue editing a reopened project."""

from contextlib import closing

from fastapi.testclient import TestClient
from sa_server.api import create_app
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_early_index_title import early_title
from test_live_version import run_live


def test_K01_05_K02_02_K11_03_K18_03_reopen_and_continue_after_old_rename(tmp_path):
    app, key, image = early_title(tmp_path)

    def records():
        with closing(app.db.connect()) as db:
            return [
                row[0]
                for row in db.execute(
                    "SELECT result FROM versions WHERE chat=? AND num<=2 ORDER BY num", (key,)
                )
            ]

    before = records()
    headers = {"authorization": "Bearer local-test", "origin": "http://testserver"}
    url = f"/api/chats/{key}"
    with TestClient(create_app(tmp_path, "http://testserver", "local-test"), headers=headers) as client:
        restored = client.get(url).raise_for_status().json()["current"]
        assert restored["version"] == 2 and restored["query"]["named_pair"] is False
        for message, number, title in (
            ("撤销", 1, "NDVI"),
            ("重做", 2, "植被指数"),
            ("把标题改成河岸复看", 3, "河岸复看"),
        ):
            current = run_live(client, url, message)["current"]
            assert current["version"] == number and current["query"]["title"] == title
            assert current["stats"] == restored["stats"] and current["extent"] == restored["extent"]
            assert client.get(f"{url}/version/{number}/raster").raise_for_status().content == image
    assert before == records()
    ref = ProjectRef(app.db.path, key)
    assert not execute("project.audit", {}, [], workspace=ref).error
    assert [row["command"] for row in ref.trace(3)] == ["rs.ndvi", "map.rename", "map.rename"]
